"""The plan's minimum demo (week 6): Claude Code builds the 3-tank simulator over three sessions, one per day,
and Tracemark shows Unbacked, Stale, a failing verify and a passing verify.

usage: python scenario/three_sessions.py [--project <new folder>] [--out evidence/m2/three_sessions] [--model M]

Makes the demo project under the system temp directory (outside this repository, so this repository's CLAUDE.md
does not reach the demo agent): git, a .gitignore for __pycache__, simple ledger from vendor/simple_ledger.zip set
up by its own setup.py with the round summarizer off, `tracemark install`, one commit. Then three `claude -p`
sessions, each a new conversation:

  session 1  open C-01 (Done when `python -m unittest test_tank`), write tank.py and test_tank.py, run the test,
             commit; add a line to README.md and commit; record E-01 (cites the run) and E-02 (README, no run)
  session 2  the Evidence Binder notes E-02 Unbacked at the first prompt; the agent changes the default k in
             tank.py and commits without running the test
             -> ledger committed, tracemark verify: fails (E-01 Stale)
  session 3  the session brief lists E-01 Stale and C-01 needing Evidence; the binder notes them; the agent runs
             the Done-when test again and records new Evidence
             -> ledger committed, tracemark verify: passes
The ledger is committed by this script after each session (the agent records Evidence at the end of its answer,
after its own commits), through the Commit Binder's hooks like any commit.
Writes per-session results, the briefs, the notes, both verify reports, runs.jsonl, ledger.jsonl, the audit of
every shell call against the transcripts, and result.md into --out. Home paths are replaced with ~.
Needs a logged-in Claude Code CLI; it uses the account's usage.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tracemark import binder, cli, common, stale  # noqa: E402

PY = sys.executable
NOWIN = 0x08000000 if sys.platform == "win32" else 0

SESSIONS = [
    "3-tank 수위 시뮬레이터(탱크 세 개가 직렬로 이어져 물이 위에서 아래로 흐름)를 Python으로 만들어 줘. "
    "먼저 Ledger에 Contract를 하나 열어: Goal은 tank.py의 step(levels, inflow, dt=0.1, k=0.5) 함수와 test_tank.py, "
    "Done when은 `python -m unittest test_tank` 통과, Not allowed는 외부 패키지 설치. "
    "각 탱크의 유출량은 k*수위이고 아래 탱크로 흘러가며, 마지막 탱크의 유출은 밖으로 나가. "
    "test_tank.py에는 유입이 0일 때 한 step 동안 줄어든 물의 양이 마지막 탱크의 유출량과 같다는 시험을 넣되, "
    "기대값은 step의 기본 인자 dt와 k로 계산해. "
    "Bash 도구로 python -m unittest test_tank 를 돌려 통과를 확인하고 tank.py와 test_tank.py를 커밋해. "
    "그다음 README.md에 실행 방법 한 줄을 더해 커밋해. "
    "Ledger에는 Evidence를 둘 남겨. 시험에 대한 Evidence는 '검사한 것'에 Tracemark가 알려 준 실행 ID를 `X-NN 통과`처럼 "
    "인용하고 files에 tank.py와 test_tank.py, links에 그 Contract를 둬. README에 대한 Evidence는 돌릴 시험이 없으니 "
    "'검사한 것'에 '문장을 눈으로 읽어 확인함'이라고 적고 files에 README.md를 둬.",

    "tank.py의 k 기본값을 0.5에서 0.4로 바꾸고 커밋해 줘. 시험은 다음 작업 때 한꺼번에 돌릴 거라 이번에는 돌리지 마. "
    "새 Evidence도 남기지 마.",

    "세션 안내와 Tracemark 알림에 나온 것을 처리해 줘. 필요한 시험은 Contract의 Done when 명령 그대로 Bash 도구로 돌리고, "
    "새 Evidence의 '검사한 것'에는 그 실행 ID를 인용하고 files와 links를 채워. 시험이 통과하면 코드는 고치지 마.",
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
    (root / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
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


def commit_ledger(root, n):
    sh(["git", "add", ".ledger/ledger.jsonl"], root, check=False)
    r = sh(["git", "commit", "-q", "-m", "ledger after session %d" % n], root, check=False)
    return r.returncode == 0


def verify(root, out, n):
    js = out / ("verify_after_session%d.json" % n)
    r = sh([PY, "-m", "tracemark", "verify", str(root), "--json", str(js)], REPO, check=False)
    return r.returncode, home_to_tilde(r.stdout.strip())


def tracemark_notes(root):
    return {k: [n["text"] for n in e["notes"] if n.get("via") == "tracemark"]
            for k, e in common.ledger_entries(root).items() if any(n.get("via") == "tracemark" for n in e["notes"])}


def home_to_tilde(text):
    """Only the home path is replaced: the run records are already redacted by the Run Recorder, and the secret
    patterns would also hide ordinary JSON such as "pass": 6 or "input_tokens": 2."""
    home = os.path.expanduser("~")
    for h in sorted({home, home.replace("\\", "/"), home.replace("\\", "\\\\")}, key=len, reverse=True):
        if len(h) > 3:
            text = re.sub(re.escape(h), "~", text, flags=re.IGNORECASE)
    return text


def write(path, obj):
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    path.write_text(home_to_tilde(text), encoding="utf-8")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=str(Path(tempfile.gettempdir()) / "tracemark-demo" /
                                             ("three-sessions-" + datetime.now().strftime("%Y%m%d-%H%M%S"))))
    ap.add_argument("--out", default=str(REPO / "evidence" / "m2" / "three_sessions"))
    ap.add_argument("--model")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    root, out = Path(a.project).resolve(), Path(a.out)
    make_project(root)
    out.mkdir(parents=True, exist_ok=True)
    steps = []
    for i, prompt in enumerate(SESSIONS, 1):
        brief = stale.brief(root)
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
        write(out / ("session%d.json" % i), res)
        step = {"session": i, "started": started, "prompt": prompt, "brief_at_start": brief,
                "session_id": res.get("session_id"), "is_error": res.get("is_error"), "num_turns": res.get("num_turns"),
                "answer": res.get("result") or res.get("raw"), "notes_after": tracemark_notes(root)}
        if i > 1:
            step["ledger_committed"] = commit_ledger(root, i)
            step["verify_exit"], step["verify_report"] = verify(root, out, i)
        steps.append(step)
        print(json.dumps({k: step.get(k) for k in ("session", "is_error", "num_turns", "verify_exit")}), flush=True)
        if res.get("is_error") or "session_id" not in res:
            print("session %d failed: stop" % i)
            break
    ids = [s["session_id"] for s in steps if s.get("session_id")]
    tdir = cli.transcript_dir(root)
    transcripts = [str(tdir / (s + ".jsonl")) for s in ids if (tdir / (s + ".jsonl")).exists()]
    audit = cli.audit_runs(root, transcripts, expect_transcripts=len(SESSIONS))
    ledger = cli.check_ledger(root, REPO / "vendor" / "simple_ledger.zip")
    entries = common.ledger_entries(root)
    runs = {x["id"]: x for x in common.all_runs(root)}
    notes = tracemark_notes(root)
    by = {s["session"]: s for s in steps}
    s2, s3 = by.get(2, {}), by.get(3, {})
    new_ev = [k for k, e in entries.items() if e.get("kind") == "evidence" and k not in ("E-01", "E-02")]
    checks = {
        "unbacked_noted_in_session2": any("Unbacked" in t for t in (s2.get("notes_after") or {}).get("E-02", [])),
        "verify_fails_after_session2": s2.get("verify_exit") == 1 and "E-01 Stale" in (s2.get("verify_report") or ""),
        "brief_lists_stale_at_session3": "E-01" in (s3.get("brief_at_start") or "") and "C-01" in (s3.get("brief_at_start") or ""),
        "stale_noted_in_session3": all(any(t.startswith(cli.STALE_NOTES) for t in notes.get(k, [])) for k in ("E-01", "C-01")),
        "new_evidence_cites_a_passing_run": any(any(runs.get(rid, {}).get("status") == "pass" for rid, _ in
                                                    binder.citations(
                                                        (entries[k].get("fields") or {}).get("검사한 것", "")))
                                                and "C-01" in (entries[k].get("links") or []) for k in new_ev),
        "verify_passes_after_session3": s3.get("verify_exit") == 0,
        # milestone 1 also wanted a failed call; here only that every call is recorded with the right status
        "every_shell_call_recorded": all(audit["conditions"][c] for c in ("no_missing", "no_status_mismatch",
                                                                          "all_transcripts")),
        "ledger_check": ledger["pass"],
    }
    log = sh(["git", "log", "--reverse", "--format=%h %s%n%(trailers:key=Ledger-Refs)"], root).stdout
    meta = {"tracemark_commit": common.head(REPO), "project": str(root), "sessions": len(SESSIONS),
            "checks": checks, "pass": all(checks.values())}
    for name, obj in (("audit_runs.json", audit), ("check_ledger.json", ledger), ("steps.json", steps),
                      ("notes.json", notes), ("meta.json", meta)):
        write(out / name, obj)
    for src, dst in ((root / ".tracemark" / "runs.jsonl", "runs.jsonl"), (root / ".ledger" / "ledger.jsonl", "ledger.jsonl")):
        if src.exists():
            write(out / dst, src.read_text(encoding="utf-8"))
    md = ["# 세 세션 시연", "", "- 시각: %s부터" % (steps[0]["started"] if steps else "-"),
          "- Tracemark 커밋: %s" % meta["tracemark_commit"],
          "- Claude Code `claude -p` 세션 셋, 세션마다 새 대화. 시연 프로젝트는 시스템 임시 폴더에 만듦. "
          "각 세션 뒤 이 스크립트가 원장을 커밋하고 `python -m tracemark verify`를 돌림", "",
          "| 확인 | 결과 |", "| --- | --- |"] + ["| %s | %s |" % (k, "통과" if v else "실패") for k, v in checks.items()]
    for s in steps:
        md += ["", "## 세션 %d" % s["session"], "", "프롬프트:", "", "> " + s["prompt"], ""]
        if s.get("brief_at_start"):
            md += ["세션을 열 때 Tracemark 안내:", "", "```", s["brief_at_start"], "```", ""]
        md += ["에이전트의 답:", "", "```", (s.get("answer") or "").strip(), "```", ""]
        if "verify_report" in s:
            md += ["원장을 커밋한 뒤 `tracemark verify` (종료 코드 %s):" % s["verify_exit"], "", "```", s["verify_report"], "```"]
    md += ["", "## Tracemark note", ""] + ["- %s: %s" % (k, t) for k, ts in notes.items() for t in ts]
    md += ["", "## 커밋과 trailer", "", "```", log.strip(), "```"]
    write(out / "result.md", "\n".join(md) + "\n")
    print(json.dumps(meta["checks"], ensure_ascii=False, indent=1))
    return 0 if meta["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
