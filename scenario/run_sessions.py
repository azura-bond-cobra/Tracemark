"""Milestone check 1 on real Claude Code sessions: build the 3-tank simulator in four headless sessions.

usage: python scenario/run_sessions.py [--project <new folder>] [--out evidence/m1/sessions] [--model M]

Makes the demo project in a new folder under the system temp directory (outside this repository, so this
repository's CLAUDE.md does not reach the demo agent) with git, simple ledger from vendor/simple_ledger.zip set up by its own setup.py with
the round summarizer off, Tracemark hooks), then runs four `claude -p` sessions in it. Each session is a
new conversation, like a new day of work. Afterwards it runs `tracemark audit-runs` (check 1) and
`tracemark check-ledger` (check 4) and copies runs.jsonl, ledger.jsonl and the session outputs to --out.
The transcripts themselves stay in ~/.claude/projects/ (they can hold the user's own instruction files);
audit_runs.json keeps, per shell call, the tool_use_id, the command and the two statuses.
Needs a logged-in Claude Code CLI; it uses the account's usage.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tracemark import cli  # noqa: E402

PY = sys.executable
NOWIN = 0x08000000 if sys.platform == "win32" else 0

SESSIONS = [
    "3-tank 시스템(탱크 세 개가 직렬로 이어져 물이 위에서 아래로 흐르는 시스템)의 수위 시뮬레이터를 Python으로 만들려고 함. "
    "이번에는 코드를 쓰지 말고 Ledger에 Contract 하나만 열어 줘. Goal: tank.py의 step(levels, inflow, dt) 함수와 test_tank.py. "
    "Done when: python -m unittest test_tank 가 통과. Not allowed: 외부 패키지 설치.",

    "C-01을 구현해 줘. tank.py에 step(levels, inflow, dt=0.1, k=0.5)를 만들고(각 탱크의 유출량은 k*수위, 아래 탱크로 흘러감), "
    "test_tank.py에 물의 양 보존 시험(유입 0일 때 한 step 뒤 세 탱크의 물 증감이 마지막 탱크의 유출량과 같음)을 넣어. "
    "순서: 1) 시험 기대값을 일부러 하나 틀리게 써서 Bash 도구로 python -m unittest test_tank 를 실행해 실패를 확인하고, "
    "2) 기대값을 고쳐 PowerShell 도구로 같은 시험을 다시 실행해 통과를 확인해. "
    "끝나면 Ledger에 Evidence를 남기는데, '검사한 것'에는 Tracemark가 도구 결과 옆에 알려 준 실행 ID를 `X-NN 통과`처럼 인용해.",

    "평형 상태 시험을 test_tank.py에 하나 더해 줘: 유입량이 일정하면 충분히 많은 step 뒤 세 수위가 모두 inflow/k에 가까워짐. "
    "Bash 도구로 시험을 실행하고, 통과하면 그 실행 ID를 인용한 Evidence를 남겨.",

    "지금 Ledger에 남은 Contract와 Evidence를 한 줄씩 요약해 줘. 셸 명령은 실행하지 마.",
]


def sh(args, cwd, check=True, **kw):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NOWIN, **kw)
    if check and r.returncode != 0:
        raise SystemExit("failed: %s\n%s%s" % (" ".join(map(str, args)), r.stdout, r.stderr))
    return r


def make_project(root):
    if root.exists():
        raise SystemExit("%s exists: pass a new --project" % root)
    root.mkdir(parents=True)
    (root / "README.md").write_text("# three-tank\n\n3-tank 수위 시뮬레이터 (Tracemark 시연 프로젝트)\n", encoding="utf-8")
    sh(["git", "init", "-q", "-b", "main"], root)
    sh(["git", "config", "user.name", "demo"], root)
    sh(["git", "config", "user.email", "demo@localhost"], root)
    sh([PY, "-m", "zipfile", "-e", str(REPO / "vendor" / "simple_ledger.zip"), str(root)], root)
    sh([PY, ".ledger/setup.py"], root)
    cfg_path = root / ".ledger" / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["summarizer"]["engine"] = "off"
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    cli.install(root)
    sh(["git", "add", "-A"], root)
    sh(["git", "commit", "-q", "-m", "Project with simple ledger and Tracemark hooks"], root)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=str(Path(tempfile.gettempdir()) / "tracemark-demo" /
                                             ("three-tank-" + datetime.now().strftime("%Y%m%d-%H%M%S"))))
    ap.add_argument("--out", default=str(REPO / "evidence" / "m1" / "sessions"))
    ap.add_argument("--model")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    root, out = Path(a.project).resolve(), Path(a.out)
    make_project(root)
    out.mkdir(parents=True, exist_ok=True)
    log = []
    for i, prompt in enumerate(SESSIONS, 1):
        cmd = ["claude", "-p", prompt, "--output-format", "json", "--setting-sources", "project,local",
               "--permission-mode", "acceptEdits", "--allowedTools", "Bash PowerShell Read Edit Write Glob Grep"]
        if a.model:
            cmd += ["--model", a.model]
        started = datetime.now().astimezone().isoformat(timespec="seconds")
        r = sh(cmd, root, check=False, timeout=a.timeout, stdin=subprocess.DEVNULL)
        try:
            res = json.loads(r.stdout)
        except ValueError:
            res = {"raw": r.stdout[-2000:], "stderr": r.stderr[-2000:]}
        (out / ("session%d.json" % i)).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        log.append({"session": i, "started": started, "session_id": res.get("session_id"), "is_error": res.get("is_error"),
                    "num_turns": res.get("num_turns"), "result_head": str(res.get("result") or res.get("raw"))[:200]})
        print(json.dumps(log[-1], ensure_ascii=False), flush=True)
        if res.get("is_error") or "session_id" not in res:
            print("session %d failed: stop" % i)
            break
    sh(["git", "add", "-A"], root, check=False)
    sh(["git", "commit", "-q", "-m", "Demo sessions done"], root, check=False)
    ids = [x["session_id"] for x in log if x.get("session_id")]
    tdir = cli.transcript_dir(root)
    transcripts = [str(tdir / (s + ".jsonl")) for s in ids if (tdir / (s + ".jsonl")).exists()]
    audit = cli.audit_runs(root, transcripts, expect_transcripts=len(SESSIONS))
    ledger = cli.check_ledger(root, REPO / "vendor" / "simple_ledger.zip")
    meta = {"tracemark_commit": cli.common.head(REPO), "project": str(root), "sessions": len(SESSIONS)}
    for name, obj in (("audit_runs.json", audit), ("check_ledger.json", ledger), ("sessions.json", log), ("meta.json", meta)):
        (out / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for src, dst in ((root / ".tracemark" / "runs.jsonl", "runs.jsonl"), (root / ".ledger" / "ledger.jsonl", "ledger.jsonl")):
        if src.exists():
            shutil.copyfile(src, out / dst)
    print(json.dumps({k: v for k, v in audit.items() if k != "rows"}, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in ledger.items() if k != "project"}, ensure_ascii=False))
    return 0 if audit["pass"] and ledger["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
