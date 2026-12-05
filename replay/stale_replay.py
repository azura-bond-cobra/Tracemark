"""Stale propagation on a real simple ledger (week 3 of the plan: propagation test case).

usage: python replay/stale_replay.py [--out evidence/m2/stale_replay]

Uses replay.py's fresh project (git, tank.py and test_tank.py, simple ledger with its server, `tracemark install`,
so the Commit Binder's git hooks are on). Runs real commands and feeds them to Tracemark's hooks the way Claude
Code would, and opens and closes rounds the way the ledger's hooks do:

  round 1  edit tank.py, run the test (passes), commit, record C-01 and E-01 (cites that run, files tank.py,
           links C-01)
  prompt 2 the binder checks E-01; nothing is stale: the commit came after the check and the content is the same
  prompt 3 tank.py was edited again without a new test run: E-01 Stale, C-01 needs Evidence again, both noted
           through the adapter path; the SessionStart brief lists them
  round 3  run the test again, record E-02 (cites the new run, links C-01)
  prompt 4 E-02 is backed; C-01 no longer needs Evidence; E-01 stays stale, superseded by E-02; the brief is empty
Then check-ledger (milestone check 4, now also: the entries with Stale notes are the ones the binder noted).
Writes result.json and result.md into --out.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import replay as rp  # noqa: E402  (replay.py, next to this script)
from tracemark import cli, commit, common, stale  # noqa: E402

SESSION = "stale-replay-1"
TEST = "python -m unittest -q test_tank"


def run_test(root, n):
    r = rp.sh(TEST, root, check=False, shell=True)
    if r.returncode:
        raise SystemExit("test failed:\n" + r.stdout + r.stderr)
    out = rp.hook(root, "post", {"session_id": SESSION, "cwd": str(root), "hook_event_name": "PostToolUse",
                                 "tool_name": "Bash", "tool_input": {"command": TEST},
                                 "tool_use_id": "toolu_stale_%02d" % n,
                                 "tool_response": {"stdout": r.stdout, "stderr": r.stderr, "interrupted": False}})
    return re.search(r"X-\d+", out["hookSpecificOutput"]["additionalContext"]).group(0)


def prompt(root, api, text):
    """The binder's UserPromptSubmit hook and, 0.5 s later, the ledger's round for that prompt (they run in parallel)."""
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(root))
    proc = subprocess.Popen([rp.PY, str(REPO / "tracemark" / "hook.py"), "prompt"], cwd=root, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, encoding="utf-8", creationflags=rp.NOWIN, env=env)
    proc.stdin.write(json.dumps({"session_id": SESSION, "cwd": str(root), "hook_event_name": "UserPromptSubmit",
                                 "prompt": text}))
    proc.stdin.close()
    time.sleep(0.5)
    rid = api("POST", "/api/rounds", {"prompt": text, "session": SESSION, "author": "hook", "client": "claude"})["id"]
    out = proc.stdout.read()
    proc.wait(timeout=60)
    return rid, json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else None


def session_brief(root):
    out = rp.hook(root, "start", {"session_id": SESSION, "cwd": str(root), "hook_event_name": "SessionStart",
                                  "source": "startup"})
    return out["hookSpecificOutput"]["additionalContext"] if out else None


def block(api, rid, n, cmds):
    api("POST", "/api/rounds/%s/commit" % rid, {"author": "hook", "client": "claude", "via": "block", "session": SESSION,
                                                "submission": "stale-%d" % n, "commands": cmds})


def close(api, rid):
    api("POST", "/api/rounds/%s/close" % rid, {"author": "hook", "client": "claude", "session": SESSION,
                                              "answer": "(replay)", "record_state": "됨", "summary_state": "off"})


def evidence(title, rid, links):
    return {"op": "add", "kind": "evidence", "title": title, "links": links, "files": ["tank.py"],
            "fields": {"검사한 것": "%s 실행 결과 %s 통과" % (TEST, rid), "검사하지 않은 것": "수치 안정성"}}


def notes_of(api):
    return {e["id"]: [n["text"] for n in e["notes"] if n.get("via") == "tracemark"] for e in api("GET", "/api/entries")["entries"]}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "evidence" / "m2" / "stale_replay"))
    a = ap.parse_args()
    root = rp.make_project()
    lib = common.load_ledger_lib(root)
    cfg = lib.load_config()
    api = lambda m, p, b=None: lib.api(cfg, m, p, b)
    steps = []
    try:
        tank = root / "tank.py"
        r1 = api("POST", "/api/rounds", {"prompt": "dt를 0.05로", "session": SESSION, "author": "hook", "client": "claude"})["id"]
        tank.write_text(tank.read_text(encoding="utf-8").replace("dt=0.1", "dt=0.05"), encoding="utf-8")
        x1 = run_test(root, 1)
        rp.sh(["git", "add", "tank.py"], root)
        rp.sh(["git", "commit", "-q", "-m", "smaller step"], root)
        trailer = commit.read_trailer(rp.sh(["git", "log", "-1", "--format=%B"], root).stdout)
        block(api, r1, 1, [{"op": "add", "kind": "contract", "title": "3-tank step 함수", "ref": "c",
                            "fields": {"Done when": "test_tank 통과"}},
                           dict(evidence("dt 0.05 시험", x1, ["c"]))])
        close(api, r1)
        steps.append({"step": "라운드 1: tank.py 고침, %s 통과, 커밋, C-01과 E-01 기록" % x1, "commit_trailer": trailer})

        r2, ctx = prompt(root, api, "결과 확인")
        res = stale.evaluate(root, *stale.load(root))
        steps.append({"step": "프롬프트 2: 대조", "context": ctx, "E-01": res["evidence"]["E-01"]["state"],
                      "C-01_needs": res["contracts"]["C-01"]["needs"], "brief": session_brief(root)})
        close(api, r2)

        tank.write_text(tank.read_text(encoding="utf-8").replace("k=0.5", "k=0.4"), encoding="utf-8")
        r3, ctx = prompt(root, api, "k를 바꾼 뒤")
        res = stale.evaluate(root, *stale.load(root))
        steps.append({"step": "프롬프트 3: 시험 없이 tank.py를 다시 고친 뒤", "context": ctx,
                      "E-01": res["evidence"]["E-01"]["state"], "C-01_needs": res["contracts"]["C-01"]["needs"],
                      "brief": session_brief(root)})
        x2 = run_test(root, 2)
        block(api, r3, 3, [evidence("k 0.4 시험", x2, ["C-01"])])
        close(api, r3)

        r4, ctx = prompt(root, api, "다시 확인")
        res = stale.evaluate(root, *stale.load(root))
        steps.append({"step": "프롬프트 4: %s 통과를 인용한 E-02 뒤" % x2, "context": ctx,
                      "E-01": res["evidence"]["E-01"]["state"], "E-01_superseded_by": res["evidence"]["E-01"]["superseded_by"],
                      "E-02": res["evidence"]["E-02"]["state"], "C-01_needs": res["contracts"]["C-01"]["needs"],
                      "brief": session_brief(root)})
        close(api, r4)
        notes = notes_of(api)
        ledger_check = cli.check_ledger(root, REPO / "vendor" / "simple_ledger.zip")
    finally:
        rp.sh([rp.PY, ".ledger/ledger.py", "down"], root, check=False)

    s2, s3, s4 = steps[1], steps[2], steps[3]
    checks = {
        "commit_after_check_is_fresh": s2["E-01"] == "fresh" and not s2["C-01_needs"] and s2["brief"] is None,
        "edit_makes_evidence_and_contract_stale": s3["E-01"] == "stale" and s3["C-01_needs"] == [
            {"evidence": "E-01", "paths": ["tank.py"]}] and "E-01" in (s3["brief"] or "") and "C-01" in (s3["brief"] or ""),
        "stale_noted_once_each": [len([t for t in notes.get(k, []) if t.startswith(cli.STALE_NOTES)]) for k in ("E-01", "C-01")] == [1, 1],
        "new_evidence_clears_contract": s4["E-02"] == "fresh" and not s4["C-01_needs"] and s4["E-01_superseded_by"] == ["E-02"]
                                        and s4["brief"] is None,
        "ledger_check": ledger_check["pass"],
    }
    result = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "project": root.name,
              "tracemark_commit": common.head(REPO), "steps": steps, "notes": notes, "checks": checks,
              "check4": {k: v for k, v in ledger_check.items() if k != "project"}, "pass": all(checks.values())}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# Stale 전파 재생", "", "- 시각: %s" % result["time"], "- Tracemark 커밋: %s" % result["tracemark_commit"],
          "- 실제 simple ledger 서버, `tracemark install`을 한 새 프로젝트, 실제로 돌린 시험", ""]
    md += ["| 확인 | 결과 |", "| --- | --- |"] + ["| %s | %s |" % (k, "통과" if v else "실패") for k, v in checks.items()]
    for s in steps:
        md += ["", "## " + s["step"], ""]
        for k, v in s.items():
            if k == "step" or v in (None, [], ""):
                continue
            md += ["- %s:" % k, "", "```", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False), "```", ""]
    md += ["## Tracemark note", ""] + ["- %s: %s" % (k, t) for k, ts in notes.items() for t in ts]
    (out / "result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "ledger.jsonl").write_text((root / ".ledger" / "ledger.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    (out / "runs.jsonl").write_text((root / ".tracemark" / "runs.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({"project": root.name, "checks": checks, "pass": result["pass"]}, ensure_ascii=False, indent=1))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
