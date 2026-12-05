"""Run reuse and the registered test command on a real simple ledger (week 5 of the plan).

usage: python replay/week5_replay.py [--out evidence/m2/week5_replay]

Uses replay.py's fresh project (git, tank.py and test_tank.py, simple ledger with its server, `tracemark install`).
Commands are real and go through Tracemark's Run Recorder hook; rounds are opened, written and closed the way the
ledger's hooks do, and the Evidence Binder runs from its UserPromptSubmit hook:

  round 1  C-01 registers `python -m unittest test_tank` in Done when; the test runs (X-01, with -q);
           E-01 and E-02 both cite X-01 (one test run may back several claims written together)
  prompt 2 the binder checks E-01 and E-02: both backed
  round 2  E-03 cites X-01 again; `python --version` runs (X-02) and E-04 cites it; the test runs again (X-03)
           and E-05 cites it
  prompt 3 the binder notes E-03 (재사용) and E-04 (등록 시험 명령 아님); E-05 is backed
Then check-ledger (milestone check 4). Writes result.json, result.md, ledger.jsonl and runs.jsonl into --out.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import replay as rp  # noqa: E402  (replay.py, next to this script)
import stale_replay as sr  # noqa: E402
from tracemark import binder, cli, common  # noqa: E402

TEST = sr.TEST
OTHER = "python --version"


def run(root, cmd, n):
    r = rp.sh(cmd, root, check=False, shell=True)
    if r.returncode:
        raise SystemExit("%s failed:\n%s%s" % (cmd, r.stdout, r.stderr))
    out = rp.hook(root, "post", {"session_id": sr.SESSION, "cwd": str(root), "hook_event_name": "PostToolUse",
                                 "tool_name": "Bash", "tool_input": {"command": cmd},
                                 "tool_use_id": "toolu_week5_%02d" % n,
                                 "tool_response": {"stdout": r.stdout, "stderr": r.stderr, "interrupted": False}})
    return re.search(r"X-\d+", out["hookSpecificOutput"]["additionalContext"]).group(0)


def evidence(title, cited, links):
    return {"op": "add", "kind": "evidence", "title": title, "links": links, "files": ["tank.py"],
            "fields": {"검사한 것": cited, "검사하지 않은 것": "수치 안정성"}}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "evidence" / "m2" / "week5_replay"))
    a = ap.parse_args()
    root = rp.make_project()
    lib = common.load_ledger_lib(root)
    cfg = lib.load_config()
    api = lambda m, p, b=None: lib.api(cfg, m, p, b)
    steps = []
    try:
        r1 = api("POST", "/api/rounds", {"prompt": "step 함수 시험", "session": sr.SESSION, "author": "hook",
                                         "client": "claude"})["id"]
        x1 = run(root, TEST, 1)
        done = "`python -m unittest test_tank` 통과"
        sr.block(api, r1, 1, [{"op": "add", "kind": "contract", "title": "3-tank step 함수", "ref": "c",
                               "fields": {"Done when": done}},
                              evidence("step 시험", "%s 실행 결과 %s 통과" % (TEST, x1), ["c"]),
                              evidence("수위 음수 없음", "같은 실행 %s 통과로 확인" % x1, ["c"])])
        sr.close(api, r1)
        steps.append({"step": "라운드 1: C-01 등록(Done when %s), %s 통과, E-01과 E-02가 함께 %s 인용" % (done, x1, x1)})

        r2, ctx = sr.prompt(root, api, "다음 작업")
        steps.append({"step": "프롬프트 2: 대조", "context": ctx})
        x2 = run(root, OTHER, 2)
        x3 = run(root, TEST, 3)
        sr.block(api, r2, 2, [evidence("다시 확인", "%s 통과" % x1, ["C-01"]),
                              evidence("빈 실행", "%s 통과" % x2, ["C-01"]),
                              evidence("새 시험", "%s 실행 결과 %s 통과" % (TEST, x3), ["C-01"])])
        sr.close(api, r2)
        steps.append({"step": "라운드 2: E-03이 %s를 다시 인용, `%s`(%s)를 인용한 E-04, %s 통과를 인용한 E-05"
                              % (x1, OTHER, x2, x3)})

        r3, ctx = sr.prompt(root, api, "결과 확인")
        sr.close(api, r3)
        steps.append({"step": "프롬프트 3: 대조", "context": ctx})
        entries = {e["id"]: e for e in api("GET", "/api/entries")["entries"]}
        notes = sr.notes_of(api)
        ledger_check = cli.check_ledger(root, REPO / "vendor" / "simple_ledger.zip")
    finally:
        rp.sh([rp.PY, ".ledger/ledger.py", "down"], root, check=False)

    ev = sorted((k for k, e in entries.items() if e["kind"] == "evidence"), key=common.id_key)
    rounds = {k: binder.origin(entries[k]) for k in ev}
    checks = {
        "entries_carry_their_round": all(rounds.values()) and rounds["E-01"] == rounds["E-02"] != rounds["E-03"],
        "same_round_may_share_a_run": not notes.get("E-01") and not notes.get("E-02"),
        "reuse_noted": notes.get("E-03") == ["[Tracemark] 재사용: %s는 E-01가 이미 통과 근거로 인용함" % x1],
        "unregistered_command_noted": len(notes.get("E-04", [])) == 1
                                      and notes["E-04"][0].startswith("[Tracemark] 등록 시험 명령 아님"),
        "registered_command_backed": not notes.get("E-05"),
        "ledger_check": ledger_check["pass"],
    }
    result = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "project": root.name,
              "tracemark_commit": common.head(REPO), "runs": {"test": [x1, x3], "other": x2}, "rounds": rounds,
              "steps": steps, "notes": notes, "checks": checks,
              "check4": {k: v for k, v in ledger_check.items() if k != "project"}, "pass": all(checks.values())}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# 실행 ID 재사용과 등록 시험 명령 대조 재생", "", "- 시각: %s" % result["time"],
          "- Tracemark 커밋: %s" % result["tracemark_commit"],
          "- 실제 simple ledger 서버, `tracemark install`을 한 새 프로젝트, 실제로 돌린 명령", ""]
    md += ["| 확인 | 결과 |", "| --- | --- |"] + ["| %s | %s |" % (k, "통과" if v else "실패") for k, v in checks.items()]
    md += ["", "| Evidence | 라운드 | 검사한 것 | Tracemark note |", "| --- | --- | --- | --- |"]
    for k in ev:
        cells = [k, rounds[k] or "-", entries[k]["fields"].get("검사한 것", ""), " / ".join(notes.get(k, [])) or "-"]
        md.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    for s in steps:
        md += ["", "## " + s["step"]]
        if s.get("context"):
            md += ["", "```", s["context"], "```"]
    (out / "result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "ledger.jsonl").write_text((root / ".ledger" / "ledger.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    (out / "runs.jsonl").write_text((root / ".tracemark" / "runs.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({"project": root.name, "checks": checks, "pass": result["pass"]}, ensure_ascii=False, indent=1))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
