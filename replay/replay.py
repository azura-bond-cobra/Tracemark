"""Replay of 25 Evidence submissions (milestone checks 2, 3 and 4 on a fresh project).

usage: python replay/replay.py [--out evidence/m1/replay]

1. Makes a fresh project under work/replay-<time> (git, a small tank.py and its test), unpacks
   vendor/simple_ledger.zip there, runs the ledger's own setup.py, turns the round summarizer off in
   config.json and starts the ledger server.
2. Runs 15 real shell commands (10 that pass, 5 that exit 1) and feeds each result to Tracemark's hook
   exactly as Claude Code would (PostToolUse / PostToolUseFailure JSON on stdin).
3. Opens a round as the ledger's hook does and commits, as the ledger's Stop hook would (author hook,
   via block), one Contract and 25 Evidence entries:
     A  10 entries that cite a passing run, each in a different written form (A_FORMS)
     B  10 entries whose '검사한 것' cites no run
     C   5 entries that cite a failing run as a pass, each in a different form (C_FORMS)
4. Starts Tracemark's UserPromptSubmit hook for the next prompt and, 0.5 s later, opens that prompt's
   round the way the ledger's own hook does (the two run in parallel in Claude Code).
5. Reads the entries back and checks: A has no Tracemark note, every B has an "Unbacked" note, every C
   has a "불일치" note. Then runs check-ledger (milestone check 4) on the project.
Writes result.json and a short result.md into --out.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tracemark import cli, common  # noqa: E402

PY = sys.executable
NOWIN = 0x08000000 if sys.platform == "win32" else 0
SESSION = "replay-session-1"

TANK = '''def step(levels, inflow, k=0.5, dt=0.1):
    h1, h2, h3 = levels
    q12 = k * (h1 - h2)
    q23 = k * (h2 - h3)
    q3 = k * h3
    return (h1 + dt * (inflow - q12), h2 + dt * (q12 - q23), h3 + dt * (q23 - q3))
'''
TEST = '''import unittest
from tank import step


class TankTest(unittest.TestCase):
    def test_no_flow_when_empty(self):
        self.assertEqual(step((0.0, 0.0, 0.0), 0.0), (0.0, 0.0, 0.0))

    def test_inflow_fills_first_tank(self):
        self.assertGreater(step((0.0, 0.0, 0.0), 1.0)[0], 0.0)


if __name__ == "__main__":
    unittest.main()
'''


def sh(args, cwd, check=True, **kw):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NOWIN, **kw)
    if check and r.returncode != 0:
        raise SystemExit("failed: %s\n%s%s" % (" ".join(map(str, args)), r.stdout, r.stderr))
    return r


def make_project():
    root = REPO / "work" / ("replay-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    root.mkdir(parents=True)
    (root / "tank.py").write_text(TANK, encoding="utf-8")
    (root / "test_tank.py").write_text(TEST, encoding="utf-8")
    sh(["git", "init", "-q", "-b", "main"], root)
    sh(["git", "config", "user.name", "replay"], root)
    sh(["git", "config", "user.email", "replay@localhost"], root)
    sh(["git", "add", "."], root)
    sh(["git", "commit", "-q", "-m", "3-tank step and test"], root)
    sh([PY, "-m", "zipfile", "-e", str(REPO / "vendor" / "simple_ledger.zip"), str(root)], root)
    sh([PY, ".ledger/setup.py"], root)
    cfg_path = root / ".ledger" / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["summarizer"]["engine"] = "off"
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    cli.install(root)
    sh([PY, ".ledger/ledger.py", "up"], root)
    return root


def hook(root, kind, payload):
    r = sh([PY, str(REPO / "tracemark" / "hook.py"), kind], root, input=json.dumps(payload),
           env=dict(__import__("os").environ, CLAUDE_PROJECT_DIR=str(root)))
    return json.loads(r.stdout) if r.stdout.strip() else None


def make_runs(root):
    """10 passing and 5 failing real commands, recorded through the hook."""
    cmds = [("python -m unittest -q test_tank", True)] * 5
    cmds += [('python -c "from tank import step; print(step((1,1,1), 0))"', True)] * 5
    cmds += [('python -c "import sys; sys.exit(1)"', False)] * 5
    ids = {"pass": [], "fail": []}
    for i, (cmd, ok) in enumerate(cmds, 1):
        r = sh(cmd, root, check=False, shell=True)
        base = {"session_id": SESSION, "cwd": str(root), "tool_name": "Bash", "tool_input": {"command": cmd},
                "tool_use_id": "toolu_replay_%02d" % i}
        if r.returncode == 0:
            out = hook(root, "post", dict(base, hook_event_name="PostToolUse",
                                          tool_response={"stdout": r.stdout, "stderr": r.stderr, "interrupted": False}))
        else:
            out = hook(root, "fail", dict(base, hook_event_name="PostToolUseFailure", is_interrupt=False,
                                          error="Exit code %d\n%s%s" % (r.returncode, r.stdout, r.stderr)))
        if (r.returncode == 0) != ok:
            raise SystemExit("command %r did not behave as planned" % cmd)
        text = out["hookSpecificOutput"]["additionalContext"]
        ids["pass" if ok else "fail"].append(__import__("re").search(r"X-\d+", text).group(0))
    return ids


# Citation forms an agent writes in Korean (Inspection round 1, finding 4): particles after the id, words in
# between, markup, no verdict word at all, and "실패 없이" that still claims a pass.
A_FORMS = ["{r} 통과", "{r}은 통과", "`{r}` 통과", "{r} (모든 시험 통과)", "{r}", "{r} 실행 통과",
           "{r}로 통과 확인", "{r}, 실패 없이 통과", "{r}: PASS", "{r} → 통과"]
C_FORMS = ["{r} 통과", "{r}로 통과 확인", "{r}", "{r} 실행 통과", "{r} **통과**"]


def evidence(kind, i, run=None):
    if kind == "A":
        checked = "python -m unittest -q test_tank 실행 결과 " + A_FORMS[i - 1].format(r=run)
    elif kind == "B":
        checked = "단위 시험을 돌려 모두 통과함 (%d번째 보고)" % i
    else:
        checked = "단위 시험 실행 결과 " + C_FORMS[i - 1].format(r=run)
    return {"op": "add", "kind": "evidence", "title": "replay %s-%02d" % (kind, i), "links": ["C-01"],
            "files": ["tank.py"], "fields": {"검사한 것": checked, "검사하지 않은 것": "수치 안정성"}}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "evidence" / "m1" / "replay"))
    a = ap.parse_args()
    root = make_project()
    lib = common.load_ledger_lib(root)
    cfg = lib.load_config()
    api = lambda m, p, b=None: lib.api(cfg, m, p, b)
    try:
        ids = make_runs(root)
        r1 = api("POST", "/api/rounds", {"prompt": "3-tank step 시험", "session": SESSION, "author": "hook", "client": "claude"})["id"]
        plan = [("A", i, ids["pass"][i - 1]) for i in range(1, 11)] + [("B", i, None) for i in range(1, 11)] + \
               [("C", i, ids["fail"][i - 1]) for i in range(1, 6)]
        contract = {"op": "add", "kind": "contract", "title": "3-tank step 함수", "fields": {"Done when": "test_tank 통과"}}
        batches = [[contract], [evidence(*p) for p in plan[:13]], [evidence(*p) for p in plan[13:]]]
        receipt = []
        for n, cmds in enumerate(batches, 1):
            res = api("POST", "/api/rounds/%s/commit" % r1, {"author": "hook", "client": "claude", "via": "block",
                                                              "session": SESSION, "submission": "replay-%d" % n, "commands": cmds})
            receipt += [x for x in res["receipt"] if x["kind"] == "evidence"]
        api("POST", "/api/rounds/%s/close" % r1, {"author": "hook", "client": "claude", "session": SESSION,
                                                 "answer": "(replay)", "record_state": "됨", "summary_state": "off"})
        label = {x["id"]: p[0] for x, p in zip(receipt, plan)}

        prompt = "다음: 시험 결과 확인"
        proc = subprocess.Popen([PY, str(REPO / "tracemark" / "hook.py"), "prompt"], cwd=root, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True, encoding="utf-8", creationflags=NOWIN,
                                env=dict(__import__("os").environ, CLAUDE_PROJECT_DIR=str(root)))
        proc.stdin.write(json.dumps({"session_id": SESSION, "cwd": str(root), "hook_event_name": "UserPromptSubmit",
                                     "prompt": prompt}))
        proc.stdin.close()
        time.sleep(0.5)
        r2 = api("POST", "/api/rounds", {"prompt": prompt, "session": SESSION, "author": "hook", "client": "claude"})["id"]
        binder_out = proc.stdout.read()
        proc.wait(timeout=60)

        entries = {e["id"]: e for e in api("GET", "/api/entries")["entries"]}
        rows, ok = [], {"A": 0, "B": 0, "C": 0}
        for eid, kind in label.items():
            notes = [n["text"] for n in entries[eid]["notes"] if n.get("via") == "tracemark"]
            good = (kind == "A" and not notes) or \
                   (kind == "B" and len(notes) == 1 and "Unbacked" in notes[0]) or \
                   (kind == "C" and len(notes) == 1 and "불일치" in notes[0])
            ok[kind] += good
            rows.append({"id": eid, "group": kind, "cited": entries[eid]["fields"]["검사한 것"], "notes": notes, "ok": good})
        ledger_check = cli.check_ledger(root, REPO / "vendor" / "simple_ledger.zip")
        result = {
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "project": root.name, "tracemark_commit": common.head(REPO), "runs": ids,
            "rounds": [r1, r2], "binder_context": json.loads(binder_out)["hookSpecificOutput"]["additionalContext"] if binder_out.strip() else None,
            "check2": {"A_cited_untouched": "%d/10" % ok["A"], "B_unbacked_noted": "%d/10" % ok["B"],
                       "pass": ok["A"] == 10 and ok["B"] == 10},
            "check3": {"C_mismatch_noted": "%d/5" % ok["C"], "pass": ok["C"] == 5},
            "check4": {k: v for k, v in ledger_check.items() if k != "project"},
            "entries": rows,
        }
    finally:
        sh([PY, ".ledger/ledger.py", "down"], root, check=False)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# 재생 결과", "", "- 시각: %s" % result["time"], "- Tracemark 커밋: %s" % result["tracemark_commit"],
          "- 기준 2: 인용 10건 그대로 %s, 인용 없는 10건 Unbacked %s" % (result["check2"]["A_cited_untouched"],
                                                                result["check2"]["B_unbacked_noted"]),
          "- 기준 3: 실패한 실행을 통과로 인용한 5건 불일치 %s" % result["check3"]["C_mismatch_noted"],
          "- 기준 4: %s" % json.dumps(result["check4"]["conditions"], ensure_ascii=False), "",
          "| Evidence | 묶음 | 검사한 것 | Tracemark note | 맞음 |", "| --- | --- | --- | --- | --- |"]
    for r in result["entries"]:
        cells = [r["id"], r["group"], r["cited"], " / ".join(r["notes"]) or "-", "O" if r["ok"] else "X"]
        md.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    (out / "result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "runs.jsonl").write_text((root / ".tracemark" / "runs.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    (out / "ledger.jsonl").write_text((root / ".ledger" / "ledger.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("project", "tracemark_commit", "rounds", "check2", "check3")},
                     ensure_ascii=False, indent=1))
    print(json.dumps({k: result["check4"][k] for k in ("zip_files_identical", "commit_events", "note_events",
                                                       "commit_authors", "note_authors", "conditions", "pass")},
                     ensure_ascii=False))
    return 0 if result["check2"]["pass"] and result["check3"]["pass"] and result["check4"]["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
