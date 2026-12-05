"""tracemark verify: the one check that fails. Read-only; it writes nothing to the ledger.

Everything is read from one commit (default HEAD), not from the work tree or the ledger server, so a local run
and a CI run on a fresh clone give the same answer:
  .ledger/ledger.jsonl and .tracemark/committed/runs.jsonl as they are in that commit, and that commit's files.

Range: the non-merge commits in <base>..<rev>. Without --base, from the commit that first added the Commit
Binder's hooks (.githooks/commit-msg) up to <rev>; commits before it could not carry a trailer.

Two checks:
  1. trailer: every commit in the range has a Ledger-Refs trailer (the Commit Binder writes one on every commit,
     `none` included), so a commit without one skipped the binder (--no-verify, a clone without install).
  2. evidence: every file the range changed that still exists at <rev> and is not skipped has at least one
     Evidence that is fresh against <rev> (stale.py), whose base run passed and whose citations the binder accepts
     (binder.judge with the whole ledger: citations, run reuse, the linked Contract's registered test command).
     Skipped by default: the ledger's and Tracemark's folders, .githooks/, .github/, .gitignore, .gitattributes,
     Markdown files and LICENSE files. --only and --skip (glob, repeatable) change that.
"""
import fnmatch
import json
import subprocess
from pathlib import Path

from . import binder, commit, common, stale

SKIP = [p + "*" for p in common.SKIP_PREFIXES] + [".githooks/*", ".github/*", ".gitignore", ".gitattributes",
                                                   "*.md", "LICENSE*"]


TOOL_FOLDERS = common.SKIP_PREFIXES + (".githooks/", ".github/")


class VerifyError(Exception):
    pass


def show(root, rev, path):
    """Bytes of a file at a commit (path relative to the project), or None."""
    try:
        r = subprocess.run(["git", "--no-optional-locks", "show", "%s:./%s" % (rev, path)], cwd=root,
                           capture_output=True, timeout=30, creationflags=common.NOWIN)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def resolve(root, rev):
    out = common.git(root, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
    if not out:
        raise VerifyError("커밋을 찾지 못함: %s" % rev)
    return out.strip()


def default_base(root, rev):
    """Parent of the oldest commit that added .githooks/commit-msg, or None to start at the root commit."""
    out = common.git(root, "log", "--format=%H", "--diff-filter=A", rev, "--", ".githooks/commit-msg")
    first = (out or "").split()
    if not first:
        raise VerifyError("Commit Binder를 설치한 커밋(.githooks/commit-msg)이 없음. --base로 범위를 줌")
    parent = common.git(root, "rev-parse", "--verify", "--quiet", first[-1] + "^")
    return parent.strip() if parent else None


def commits(root, base, rev):
    """[(sha, subject, message)] of the non-merge commits in base..rev, oldest first."""
    spec = ["%s..%s" % (base, rev)] if base else [rev]
    out = common.git(root, "log", "--reverse", "--no-merges", "--format=%H%x00%s%x00%B%x1e", *spec)
    if out is None:
        raise VerifyError("git log 실패")
    rows = []
    for item in out.split("\x1e"):
        parts = item.strip("\n").split("\x00")
        if len(parts) == 3:
            rows.append((parts[0], parts[1], parts[2]))
    return rows


def changed(root, sha):
    """Paths a commit added or modified (relative to the project); deletions leave nothing to verify."""
    out = common.git(root, "diff-tree", "--no-commit-id", "-r", "-z", "--no-renames", "--name-status", "--root",
                     "--relative", sha) or ""
    parts = [x for x in out.split("\0") if x]
    return [parts[i + 1] for i in range(0, len(parts) - 1, 2) if parts[i] != "D"]


def skipped(path, only, skip):
    if only and not any(fnmatch.fnmatchcase(path, g) for g in only):
        return True
    return any(fnmatch.fnmatchcase(path, g) for g in skip)


def why_not(eid, ev, entries, runs_by_id):
    """Why one Evidence that names the path does not back it, or None when it does."""
    if ev["state"] == "stale":
        return "%s Stale (%s)" % (eid, stale.describe_moved(ev["moved"]))
    if ev["state"] != "fresh":
        return "%s 판정 불가 (%s)" % (eid, ev.get("reason"))
    note = binder.judge(entries[eid], runs_by_id, entries)
    if note:
        return "%s %s" % (eid, note.replace("[Tracemark] ", ""))
    if runs_by_id[ev["run"]].get("status") != "pass":
        return "%s 기준 실행 %s가 통과가 아님" % (eid, ev["run"])
    return None


def verify(root, rev="HEAD", base=None, only=None, skip=None):
    rev = resolve(root, rev)
    if base is None:
        base = default_base(root, rev)
    elif base:
        base = resolve(root, base)
    skip = SKIP + list(skip or [])
    rows = commits(root, base, rev)
    entries = common.ledger_entries(root, show(root, rev, ".ledger/ledger.jsonl") or b"")
    runs = common.read_runs(root, text=(show(root, rev, common.COMMITTED) or b"").decode("utf-8", "replace"))[0]
    runs_by_id = {r["id"]: r for r in runs if r.get("id")}
    judged = stale.evaluate(root, entries, runs, rev=rev)
    at_rev = stale.Trees(root).get(rev)

    no_trailer = [{"commit": sha[:12], "subject": subj} for sha, subj, msg in rows
                  if commit.read_trailer(msg) is None]
    paths, ignored = {}, set()
    for sha, _, _ in rows:
        for p in changed(root, sha):
            if p not in at_rev:
                continue
            if skipped(p, only, skip):
                ignored.add(p)
            else:
                paths.setdefault(p, []).append(sha[:12])
    files = {}
    for p in sorted(paths):
        naming = [k for k, v in judged["evidence"].items() if p in v.get("paths", [])
                  or p in [stale.norm(root, f) for f in entries[k].get("files") or []]]
        backing, problems = [], []
        for k in naming:
            reason = why_not(k, judged["evidence"][k], entries, runs_by_id)
            (problems if reason else backing).append(reason or k)
        files[p] = {"commits": paths[p], "backed_by": backing, "problems": [] if backing else problems or [
            "이 파일을 files에 둔 Evidence 없음"]}
    unbacked = [p for p, v in files.items() if not v["backed_by"]]
    return {"rev": rev, "base": base, "commits": len(rows), "runs": len(runs), "evidence": len(judged["evidence"]),
            "missing_trailer": no_trailer, "files": files, "unbacked_files": unbacked,
            "skipped_files": sorted(ignored), "pass": not no_trailer and not unbacked}


def report(res):
    """Plain text for the terminal and the CI log."""
    lines = ["tracemark verify %s (base %s): 커밋 %d개, 바뀐 파일 %d개, Evidence %d건, 실행 기록 %d건" % (
        res["rev"][:12], (res["base"] or "root")[:12], res["commits"], len(res["files"]), res["evidence"], res["runs"])]
    for c in res["missing_trailer"]:
        lines.append("실패  trailer 없음: %s %s" % (c["commit"], c["subject"]))
    for p, v in res["files"].items():
        if v["backed_by"]:
            lines.append("통과  %s: %s" % (p, ", ".join(v["backed_by"])))
        else:
            lines.append("실패  %s: %s" % (p, "; ".join(v["problems"])))
    tools = [p for p in res["skipped_files"] if p.startswith(TOOL_FOLDERS)]
    other = [p for p in res["skipped_files"] if p not in tools]
    if tools:
        lines.append("건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 %d개" % len(tools))
    if other:
        lines.append("건너뜀  %s" % ", ".join(other))
    lines.append("결과: %s" % ("통과" if res["pass"] else "실패"))
    return "\n".join(lines)


def write_json(res, path):
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
