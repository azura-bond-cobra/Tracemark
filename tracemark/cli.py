"""Tracemark commands.

python -m tracemark install <project>            add the Tracemark hooks to <project>/.claude/settings.json
python -m tracemark runs <project>               list runs.jsonl
python -m tracemark audit-runs <project> [--transcript F ...] [--json OUT]
        milestone check 1: every Bash/PowerShell tool_use in the Claude Code transcripts of <project>
        (calls that were rejected or cancelled before running are left out) has a run record with the same
        tool_use_id, and the record's pass/fail matches the tool_result
python -m tracemark check-ledger <project> --zip <simple_ledger.zip> [--json OUT]
        milestone check 4: the project's .ledger code is byte-identical to the zip, and every ledger event
        Tracemark caused came through the adapter path (commit events: author adapter, via tracemark;
        the notes they carry: via tracemark, client tracemark)
"""
import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

from . import common

HOOK = (Path(__file__).resolve().parent / "hook.py").as_posix()
OURS = "tracemark/hook.py"


def install(project):
    project = Path(project).resolve()
    settings = project / ".claude" / "settings.json"
    cfg = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    hooks = cfg.setdefault("hooks", {})
    wanted = {"PostToolUse": ("Bash|PowerShell", "post"), "PostToolUseFailure": ("Bash|PowerShell", "fail"),
              "UserPromptSubmit": (None, "prompt")}
    for event, (matcher, arg) in wanted.items():
        groups = [g for g in hooks.get(event, []) if not any(OURS in h.get("command", "") for h in g.get("hooks", []))]
        group = {"hooks": [{"type": "command", "command": 'python "%s" %s' % (HOOK, arg), "timeout": 40}]}
        if matcher:
            group["matcher"] = matcher
        hooks[event] = groups + [group]
    settings.parent.mkdir(parents=True, exist_ok=True)
    tmp = settings.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(settings)
    gi = project / ".gitignore"
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    if ".tracemark/state/" not in lines:
        gi.write_text("\n".join(lines + [".tracemark/state/"]) + "\n", encoding="utf-8")
    print("installed Tracemark hooks in %s" % settings)


def transcript_dir(project):
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(Path(project).resolve()))
    return Path(os.path.expanduser("~")) / ".claude" / "projects" / slug


CANCELLED = ("doesn't want to proceed", "was rejected", "Request interrupted by user", "permission to use",
             "requested permissions")


def shell_calls(transcript):
    """tool_use ids of Bash/PowerShell calls in one transcript, with the tool_result each got."""
    uses, results = {}, {}
    for line in Path(transcript).read_text(encoding="utf-8").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        content = msg.get("content")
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
    first = result["text"].strip().splitlines()[0] if result["text"].strip() else ""
    m = re.match(r"^Exit code (-?\d+)", first)
    if m:
        return "pass" if m.group(1) == "0" else "fail"
    return "error"


def audit_runs(project, transcripts=None):
    project = Path(project).resolve()
    files = [Path(t) for t in transcripts] if transcripts else sorted(transcript_dir(project).glob("*.jsonl"))
    runs = {r.get("tool_use_id"): r for r in common.read_runs(project) if r.get("tool_use_id")}
    rows, missing, mismatch, cancelled = [], [], [], []
    for f in files:
        uses, results = shell_calls(f)
        for tid, u in uses.items():
            res = results.get(tid)
            if res and res["is_error"] and any(s in res["text"] for s in CANCELLED):
                cancelled.append(tid)
                continue
            run = runs.get(tid)
            exp = expected_status(res)
            row = {"transcript": f.name, "tool_use_id": tid, "tool": u["tool"], "command": common.redact(u["command"])[:120],
                   "expected": exp, "run_id": run and run["id"], "run_status": run and run["status"]}
            rows.append(row)
            if run is None:
                missing.append(tid)
            elif exp and run["status"] != exp:
                mismatch.append(tid)
    out = {"project": str(project), "transcripts": [f.name for f in files], "shell_calls": len(rows),
           "cancelled_excluded": len(cancelled), "missing": missing, "status_mismatch": mismatch,
           "pass": len(rows) > 0 and not missing and not mismatch, "rows": rows,
           "statuses": {s: sum(1 for r in rows if r["expected"] == s) for s in ("pass", "fail", "error")}}
    return out


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_ledger(project, zip_path):
    project = Path(project).resolve()
    diffs, same = [], 0
    with zipfile.ZipFile(zip_path) as z:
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
    events = []
    data = project / ".ledger" / "ledger.jsonl"
    for line in data.read_text(encoding="utf-8").splitlines() if data.exists() else []:
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        events.extend(obj if isinstance(obj, list) else [obj])
    ours = [e for e in events if e.get("via") == "tracemark" or e.get("client") == "tracemark"]
    commits = [e for e in ours if e.get("ev") == "commit"]
    notes = [e for e in ours if e.get("ev") == "note"]
    other = [e for e in ours if e.get("ev") not in ("commit", "note")]
    bad = [e["seq"] for e in commits if e.get("author") != "adapter" or e.get("via") != "tracemark"]
    bad += [e["seq"] for e in notes if e.get("via") != "tracemark" or e.get("client") != "tracemark"]
    bad += [e["seq"] for e in other]
    return {"project": str(project), "zip_files_identical": same, "zip_diffs": diffs,
            "tracemark_events": len(ours), "commit_events": len(commits), "note_events": len(notes),
            "commit_authors": sorted({e.get("author") for e in commits}),
            "note_authors": sorted({e.get("author") for e in notes}),
            "bad_events": bad, "pass": not diffs and not bad and len(commits) > 0}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="tracemark")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("install")
    p.add_argument("project")
    p = sub.add_parser("runs")
    p.add_argument("project")
    p = sub.add_parser("audit-runs")
    p.add_argument("project")
    p.add_argument("--transcript", action="append")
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
        for r in common.read_runs(Path(a.project).resolve()):
            print("%s %-9s exit=%-4s %s" % (r["id"], r["status"], r["exit_code"], r["command"][:90]))
        return 0
    res = audit_runs(a.project, a.transcript) if a.cmd == "audit-runs" else check_ledger(a.project, a.zip)
    text = json.dumps(res, ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    summary = {k: v for k, v in res.items() if k not in ("rows",)}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
