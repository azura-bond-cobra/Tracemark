"""tracemark verify on a real simple ledger: failing and passing (week 4 of the plan).

usage: python replay/verify_replay.py [--out evidence/m2/verify_replay]

Uses replay.py's fresh project (git, tank.py and test_tank.py, simple ledger with its server, `tracemark install`)
and commits the ledger and Tracemark set-up first, so the Commit Binder is on for every later commit. Commands
are real and go through Tracemark's hooks; rounds are opened, written and closed the way the ledger's hooks do.

  1  edit tank.py, run the test, commit; record C-01 and E-01 (cites that run) and commit the ledger -> pass
  2  edit tank.py again without running the test and commit                                         -> fail (E-01 Stale)
  3  run the test, record E-02 (cites the new run, links C-01), commit the ledger                      -> pass
  4  commit NOTES.md with --no-verify                                                                 -> fail (no trailer)
Each step runs `python -m tracemark verify <project> --json` in a subprocess, as CI would.
Writes result.json and result.md into --out.
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import replay as rp  # noqa: E402  (replay.py, next to this script)
import stale_replay as sr  # noqa: E402
from tracemark import common  # noqa: E402


def verify(root, out, n):
    js = out / ("verify_%d.json" % n)
    r = subprocess.run([rp.PY, "-m", "tracemark", "verify", str(root), "--json", str(js)], cwd=str(REPO),
                       capture_output=True, text=True, encoding="utf-8", creationflags=rp.NOWIN)
    return r.returncode, r.stdout.strip(), json.loads(js.read_text(encoding="utf-8"))


def git(root, *args):
    return rp.sh(["git", *args], root).stdout


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "evidence" / "m2" / "verify_replay"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    root = rp.make_project()
    lib = common.load_ledger_lib(root)
    cfg = lib.load_config()
    api = lambda m, p, b=None: lib.api(cfg, m, p, b)
    tank = root / "tank.py"
    steps = []

    def step(n, what, expect):
        code, text, res = verify(root, out, n)
        steps.append({"step": n, "what": what, "expect": expect, "exit": code, "report": text,
                      "ok": (code == 0) == (expect == "통과")})

    try:
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "simple ledger and Tracemark")

        r = api("POST", "/api/rounds", {"prompt": "dt를 0.05로", "session": sr.SESSION, "author": "hook", "client": "claude"})["id"]
        tank.write_text(tank.read_text(encoding="utf-8").replace("dt=0.1", "dt=0.05"), encoding="utf-8")
        x1 = sr.run_test(root, 1)
        git(root, "commit", "-q", "-am", "smaller step")
        sr.block(api, r, 1, [{"op": "add", "kind": "contract", "title": "3-tank step 함수", "ref": "c",
                              "fields": {"Done when": "test_tank 통과"}}, sr.evidence("dt 0.05 시험", x1, ["c"])])
        sr.close(api, r)
        git(root, "add", ".ledger/ledger.jsonl")
        git(root, "commit", "-q", "-m", "ledger: C-01, E-01")
        step(1, "tank.py를 고치고 %s 통과, 커밋, E-01 기록을 커밋" % x1, "통과")

        tank.write_text(tank.read_text(encoding="utf-8").replace("k=0.5", "k=0.4"), encoding="utf-8")
        git(root, "commit", "-q", "-am", "smaller k")
        step(2, "시험 없이 tank.py를 다시 고쳐 커밋", "실패")

        r = api("POST", "/api/rounds", {"prompt": "k 시험", "session": sr.SESSION, "author": "hook", "client": "claude"})["id"]
        x2 = sr.run_test(root, 2)
        sr.block(api, r, 2, [sr.evidence("k 0.4 시험", x2, ["C-01"])])
        sr.close(api, r)
        git(root, "add", ".ledger/ledger.jsonl")
        git(root, "commit", "-q", "-m", "ledger: E-02")
        step(3, "%s 통과를 인용한 E-02 기록을 커밋" % x2, "통과")

        (root / "NOTES.md").write_text("note\n", encoding="utf-8")
        git(root, "add", "NOTES.md")
        git(root, "commit", "-q", "--no-verify", "-m", "note without hooks")
        step(4, "`git commit --no-verify`로 메모(NOTES.md, 검사 대상 아님)를 커밋", "실패")
        log = git(root, "log", "--format=%h %s%n%(trailers:key=Ledger-Refs)", "--reverse")
    finally:
        rp.sh([rp.PY, ".ledger/ledger.py", "down"], root, check=False)

    result = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "project": root.name,
              "tracemark_commit": common.head(REPO), "steps": steps, "git_log": log,
              "pass": all(s["ok"] for s in steps)}
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# tracemark verify 재생", "", "- 시각: %s" % result["time"], "- Tracemark 커밋: %s" % result["tracemark_commit"],
          "- 실제 simple ledger 서버, `tracemark install`을 한 새 프로젝트, 실제로 돌린 시험. 단계마다 "
          "`python -m tracemark verify <프로젝트> --json verify_N.json`을 CI처럼 따로 돌림", "",
          "| 단계 | 한 일 | 기대 | 종료 코드 | 맞음 |", "| --- | --- | --- | --- | --- |"]
    md += ["| %d | %s | %s | %d | %s |" % (s["step"], s["what"], s["expect"], s["exit"], "O" if s["ok"] else "X")
           for s in steps]
    for s in steps:
        md += ["", "## %d. %s" % (s["step"], s["what"]), "", "```", s["report"], "```"]
    md += ["", "## 커밋과 trailer", "", "```", log.strip(), "```"]
    (out / "result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"project": root.name, "steps": [(s["step"], s["exit"], s["ok"]) for s in steps],
                      "pass": result["pass"]}, ensure_ascii=False))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
