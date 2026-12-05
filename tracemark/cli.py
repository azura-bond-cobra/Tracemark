"""Tracemark commands.

python -m tracemark install <project>            add the Tracemark hooks to <project>/.claude/settings.json and
                                                 the Commit Binder's git hooks to <project>/.githooks
python -m tracemark runs <project>               list runs.jsonl
python -m tracemark stale <project> [--json OUT] the Stale Propagator's judgement of every Evidence and Contract
python -m tracemark verify <project> [--rev R] [--base B] [--only GLOB] [--skip GLOB] [--json OUT]
        the CI check (verify.py): every commit in the range carries a Ledger-Refs trailer, and every file it
        changed has a fresh, backed, passing Evidence, read from commit R only; exit 1 when either fails
python -m tracemark audit-runs <project> [--transcript F ...] [--expect-transcripts N] [--json OUT]
        milestone check 1: every Bash/PowerShell tool_use in the Claude Code transcripts of <project>
        (calls rejected or interrupted before they ran are left out) has a run record with the same
        tool_use_id, the record's pass/fail matches the tool_result, at least one call failed, both shell
        tools were used, and (with --expect-transcripts) every expected transcript was read
python -m tracemark check-ledger <project> --zip <simple_ledger.zip> [--json OUT]
        milestone check 4: the project's .ledger code is byte-identical to the zip with no extra code files, the
        kinds in config.json equal config.default.json, every ledger event Tracemark caused came through the
        adapter path (commit events: author adapter, via tracemark; the notes they carry: via tracemark,
        client tracemark; every note that starts with [Tracemark] is one of them), and the Evidence the binder
        judged as needing a note (.tracemark/state/checked.json) are exactly the ones that got one, and so
        are the entries the Stale Propagator noted
"""
import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

from . import commit, common, stale, verify

HOOK = (Path(__file__).resolve().parent / "hook.py").as_posix()
GITHOOK = (Path(__file__).resolve().parent / "githook.py").as_posix()
PYTHON = Path(sys.executable).as_posix()
OURS = "tracemark/hook.py"


def install(project):
    project = Path(project).resolve()
    settings = project / ".claude" / "settings.json"
    cfg = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    hooks = cfg.setdefault("hooks", {})
    wanted = {"PostToolUse": ("Bash|PowerShell", "post"), "PostToolUseFailure": ("Bash|PowerShell", "fail"),
              "UserPromptSubmit": (None, "prompt"), "SessionStart": ("startup|resume|clear|compact", "start")}
    for event, (matcher, arg) in wanted.items():
        groups = [g for g in hooks.get(event, []) if not any(OURS in h.get("command", "") for h in g.get("hooks", []))]
        group = {"hooks": [{"type": "command", "command": '"%s" "%s" %s' % (PYTHON, HOOK, arg), "timeout": 40}]}
        if matcher:
            group["matcher"] = matcher
        hooks[event] = groups + [group]
    settings.parent.mkdir(parents=True, exist_ok=True)
    tmp = settings.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(settings)
    # The run log stays out of git: the ledger's Stop hook fingerprints every file git does not ignore, so a
    # tracked runs.jsonl would make every round with a shell call look like an unrecorded file change. Only
    # committed/ is tracked; the Commit Binder rewrites it at commit time, when HEAD changes anyway.
    gi = project / ".gitignore"
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    keep = [x for x in lines if x not in (".tracemark/", ".tracemark/state/", ".tracemark/*", "!.tracemark/committed/")]
    want = keep + [".tracemark/*", "!.tracemark/committed/"]
    if want != lines:
        gi.write_text("\n".join(want) + "\n", encoding="utf-8")
    print("installed Tracemark hooks in %s" % settings)
    for line in commit.install_git_hooks(project, PYTHON, GITHOOK):
        print(line)


def transcript_dir(project):
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(Path(project).resolve()))
    return Path(os.path.expanduser("~")) / ".claude" / "projects" / slug


CANCELLED = ("The user doesn't want to proceed", "User rejected", "[Request interrupted by user",
             "Claude requested permissions", "Permission to use", "This command requires approval")
EXIT_NEAR_TOP = re.compile(r"^(?:[^\n]*\n){0,2}Exit code -?\d+")


def cancelled(result):
    """A call that never ran: rejected or interrupted before it started. A result with an exit code ran."""
    if not result or not result["is_error"]:
        return False
    text = result["text"].lstrip()
    return not EXIT_NEAR_TOP.match(text) and text.startswith(CANCELLED)


def shell_calls(transcript):
    """tool_use ids of Bash/PowerShell calls in one transcript, with the tool_result each got."""
    uses, results = {}, {}
    for line in Path(transcript).read_text(encoding="utf-8").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        for c in content:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and c.get("name") in ("Bash", "PowerShell"):
                uses[c["id"]] = {"tool": c["name"], "command": (c.get("input") or {}).get("command", ""),
                                 "session": ev.get("sessionId")}
            elif c.get("type") == "tool_result":
                body = c.get("content")
                if isinstance(body, list):
                    body = "\n".join(x.get("text", "") for x in body if isinstance(x, dict))
                results[c.get("tool_use_id")] = {"is_error": bool(c.get("is_error")), "text": str(body or "")}
    return uses, results


def expected_status(result):
    if result is None:
        return None
    if not result["is_error"]:
        return "pass"
    m = re.search(r"^Exit code (-?\d+)", "\n".join(result["text"].strip().splitlines()[:3]), re.M)
    if m:
        return "pass" if m.group(1) == "0" else "fail"
    return "error"


def audit_runs(project, transcripts=None, expect_transcripts=None):
    project = Path(project).resolve()
    files = [Path(t) for t in transcripts] if transcripts else sorted(transcript_dir(project).glob("*.jsonl"))
    runs = {r.get("tool_use_id"): r for r in common.runs(project) if r.get("tool_use_id")}
    rows, missing, mismatch, skipped = [], [], [], []
    for f in files:
        uses, results = shell_calls(f)
        for tid, u in uses.items():
            res = results.get(tid)
            if cancelled(res):
                skipped.append(tid)
                continue
            run = runs.get(tid)
            exp = expected_status(res)
            rows.append({"transcript": f.name, "tool_use_id": tid, "tool": u["tool"],
                         "command": common.redact(u["command"])[:120], "expected": exp,
                         "run_id": run and run["id"], "run_status": run and run["status"]})
            if run is None:
                missing.append(tid)
            elif exp and run["status"] != exp:
                mismatch.append(tid)
    statuses = {s: sum(1 for r in rows if r["expected"] == s) for s in ("pass", "fail", "error")}
    tools = {t: sum(1 for r in rows if r["tool"] == t) for t in ("Bash", "PowerShell")}
    conditions = {"no_missing": not missing, "no_status_mismatch": not mismatch,
                  "a_failed_call": statuses["fail"] >= 1,
                  "bash_and_powershell": tools["Bash"] >= 1 and tools["PowerShell"] >= 1,
                  "all_transcripts": expect_transcripts is None or len(files) == expect_transcripts}
    return {"project": str(project), "transcripts": [f.name for f in files], "shell_calls": len(rows),
            "cancelled_excluded": len(skipped), "missing": missing, "status_mismatch": mismatch,
            "statuses": statuses, "tools": tools, "conditions": conditions, "pass": all(conditions.values()),
            "rows": rows}


def sha(data):
    return hashlib.sha256(data).hexdigest()


STALE_NOTES = ("[Tracemark] Stale:", "[Tracemark] Evidence 다시 필요:")


def check_ledger(project, zip_path):
    project = Path(project).resolve()
    led = project / ".ledger"
    diffs, same = [], 0
    with zipfile.ZipFile(zip_path) as z:
        zip_names = {i.filename for i in z.infolist() if not i.is_dir()}
        for info in z.infolist():
            if info.is_dir():
                continue
            local = project / info.filename
            if not local.exists():
                diffs.append({"file": info.filename, "problem": "missing"})
            elif sha(local.read_bytes()) != sha(z.read(info)):
                diffs.append({"file": info.filename, "problem": "differs"})
            else:
                same += 1
    extra = sorted(p.relative_to(project).as_posix() for p in led.rglob("*") if p.is_file()
                   and p.relative_to(led).parts[0] not in ("state", "__pycache__")
                   and p.name not in ("ledger.jsonl", "config.json")
                   and p.relative_to(project).as_posix() not in zip_names)
    try:
        kinds_same = (json.loads((led / "config.json").read_text(encoding="utf-8")).get("kinds")
                      == json.loads((led / "config.default.json").read_text(encoding="utf-8")).get("kinds"))
    except (OSError, ValueError):
        kinds_same = False
    events = []
    data = led / "ledger.jsonl"
    for line in data.read_text(encoding="utf-8").splitlines() if data.exists() else []:
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        events.extend(obj if isinstance(obj, list) else [obj])
    marked = [e for e in events if e.get("via") == "tracemark" or e.get("client") == "tracemark"
              or (e.get("ev") == "note" and str(e.get("text", "")).startswith("[Tracemark]"))]
    commits = [e for e in marked if e.get("ev") == "commit"]
    notes = [e for e in marked if e.get("ev") == "note"]
    other = [e for e in marked if e.get("ev") not in ("commit", "note")]
    bad = [e["seq"] for e in commits if e.get("author") != "adapter" or e.get("via") != "tracemark"]
    bad += [e["seq"] for e in notes if e.get("via") != "tracemark" or e.get("client") != "tracemark"]
    bad += [e["seq"] for e in other]
    receipt_notes = sum(1 for c in commits for r in c.get("receipt", []) if r.get("op") == "note")
    try:
        state = json.loads((project / common.DIR / "state" / "checked.json").read_text(encoding="utf-8"))
        checked, stale_state = state["evidence"], state.get("stale", {})
    except (OSError, ValueError, KeyError):
        checked, stale_state = {}, {}
    judged_note = sorted(k for k, v in checked.items() if v.get("result") == "note")
    is_stale = lambda e: str(e.get("text", "")).startswith(STALE_NOTES)
    noted = sorted({e["id"] for e in notes if not is_stale(e)})
    stale_noted = sorted({e["id"] for e in notes if is_stale(e)})
    conditions = {"zip_identical": not diffs, "no_extra_ledger_files": not extra, "kinds_unchanged": kinds_same,
                  "events_through_adapter": not bad, "receipts_match_notes": receipt_notes == len(notes),
                  "notes_match_binder": judged_note == noted,
                  "stale_notes_match": sorted(stale_state) == stale_noted}
    return {"project": str(project), "zip_files_identical": same, "zip_diffs": diffs, "extra_ledger_files": extra,
            "kinds_unchanged": kinds_same, "tracemark_events": len(marked), "commit_events": len(commits),
            "note_events": len(notes), "receipt_notes": receipt_notes, "binder_checked": len(checked),
            "binder_noted": judged_note, "stale_noted": stale_noted,
            "commit_authors": sorted({e.get("author") for e in commits}),
            "note_authors": sorted({e.get("author") for e in notes}),
            "bad_events": bad, "conditions": conditions, "pass": all(conditions.values())}


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="tracemark")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("install")
    p.add_argument("project")
    p = sub.add_parser("runs")
    p.add_argument("project")
    p = sub.add_parser("stale")
    p.add_argument("project")
    p.add_argument("--json")
    p = sub.add_parser("verify")
    p.add_argument("project")
    p.add_argument("--rev", default="HEAD")
    p.add_argument("--base")
    p.add_argument("--only", action="append")
    p.add_argument("--skip", action="append")
    p.add_argument("--json")
    p = sub.add_parser("audit-runs")
    p.add_argument("project")
    p.add_argument("--transcript", action="append")
    p.add_argument("--expect-transcripts", type=int)
    p.add_argument("--json")
    p = sub.add_parser("check-ledger")
    p.add_argument("project")
    p.add_argument("--zip", required=True)
    p.add_argument("--json")
    a = ap.parse_args(argv)
    if a.cmd == "install":
        install(a.project)
        return 0
    if a.cmd == "runs":
        for r in common.runs(Path(a.project).resolve()):
            print("%s %-10s exit=%-4s %s" % (r["id"], r["status"], r["exit_code"], r["command"][:90]))
        return 0
    if a.cmd == "stale":
        root = Path(a.project).resolve()
        entries, runs = stale.load(root)
        res = stale.evaluate(root, entries, runs)
        if a.json:
            Path(a.json).parent.mkdir(parents=True, exist_ok=True)
            Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for k, v in res["evidence"].items():
            detail = stale.describe_moved(v["moved"]) if v["state"] == "stale" else v.get("reason", "")
            sup = " (다음 Evidence가 대신함: %s)" % ", ".join(v["superseded_by"]) if v.get("superseded_by") else ""
            print("%s %-7s %-5s %s%s" % (k, v["state"], v.get("run") or "-", detail, sup))
        for k, c in res["contracts"].items():
            need = "; ".join("%s의 %s" % (n["evidence"], ", ".join(n["paths"])) for n in c["needs"])
            print("%s %-7s %s %s" % (k, "stale" if c["needs"] else "ok", c["status"] or "-", need))
        return 0
    if a.cmd == "verify":
        try:
            res = verify.verify(Path(a.project).resolve(), a.rev, a.base, a.only, a.skip)
        except verify.VerifyError as err:
            print("tracemark verify: %s" % err)
            return 2
        if a.json:
            verify.write_json(res, a.json)
        print(verify.report(res))
        return 0 if res["pass"] else 1
    if a.cmd == "audit-runs":
        res = audit_runs(a.project, a.transcript, a.expect_transcripts)
    else:
        res = check_ledger(a.project, a.zip)
    text = json.dumps(res, ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, ensure_ascii=False, indent=1))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
