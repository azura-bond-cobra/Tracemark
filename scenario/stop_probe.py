"""Does the Commit Binder make simple ledger's Stop hook ask for records it would not ask for anyway?

The Stop hook compares git_snapshot() (.ledger/lib.py) at the start and end of a round and asks for a ledger
block when it changed. This script calls that function, unchanged, around simulated rounds in throwaway projects:
one without Tracemark (baseline) and ones with `tracemark install` (Commit Binder hooks). Runs are recorded
through the Run Recorder. It does not start Claude Code.

usage: python scenario/stop_probe.py [--out evidence/m2/stop_probe.md]
"""
import argparse
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.dont_write_bytecode = True

from tracemark import cli, commit, recorder  # noqa: E402

NOWIN = 0x08000000 if sys.platform == "win32" else 0


def sh(args, cwd):
    r = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NOWIN)
    if r.returncode:
        raise SystemExit("failed: %s\n%s%s" % (" ".join(map(str, args)), r.stdout, r.stderr))
    return r.stdout


def snap(p):
    code = "import sys; sys.dont_write_bytecode=True; sys.path.insert(0, sys.argv[1]); import lib; print(lib.git_snapshot())"
    return sh([sys.executable, "-I", "-c", code, str(p / ".ledger")], p).strip()


def project(base, name, tracemark):
    p = base / name
    p.mkdir()
    with zipfile.ZipFile(REPO / "vendor" / "simple_ledger.zip") as z:
        z.extractall(p)
    sh(["git", "init", "-q"], p)
    sh(["git", "config", "user.name", "probe"], p)
    sh(["git", "config", "user.email", "probe@localhost"], p)
    (p / "app.py").write_text("x = 1\n", encoding="utf-8")
    if tracemark:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.install(p)
    sh(["git", "add", "-A"], p)
    sh(["git", "commit", "-q", "-m", "init"], p)
    return p


def run(p, n):
    recorder.record("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "python -c pass  # %d" % n},
                                    "tool_use_id": "probe-%d" % n, "tool_response": {"stdout": ""}}, p)


def edit(p, v):
    (p / "app.py").write_text("x = %d\n" % v, encoding="utf-8")


def state(p):
    st = sh(["git", "status", "--porcelain", "-uall"], p).strip()
    return st.replace("\n", ", ") if st else "깨끗"


def in_head(p):
    r = subprocess.run(["git", "cat-file", "-e", "HEAD:" + commit.COMMITTED], cwd=str(p), capture_output=True,
                       creationflags=NOWIN)
    return "예" if r.returncode == 0 else "아니오"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    git_version = sh(["git", "--version"], REPO).strip()
    base = Path(tempfile.mkdtemp(prefix="tm-stop-probe-"))
    rows = []

    def row(case, before, p):
        rows.append((case, "바뀜" if before != snap(p) else "같음", state(p), in_head(p)))

    try:
        p = project(base, "plain", False)
        b = snap(p); edit(p, 2); sh(["git", "commit", "-q", "-am", "edit"], p)
        row("Tracemark 없음: 고치고 커밋", b, p)
        edit(p, 3); b = snap(p); sh(["git", "commit", "-q", "-am", "commit only"], p)
        row("Tracemark 없음: 앞 라운드의 작업을 커밋만", b, p)

        p = project(base, "tm", True)
        b = snap(p); run(p, 1); run(p, 2)
        row("Tracemark: 셸 실행만", b, p)
        b = snap(p); edit(p, 2); run(p, 3); sh(["git", "commit", "-q", "-am", "edit"], p)
        row("Tracemark: 고치고 커밋", b, p)
        b = snap(p); run(p, 4)
        row("Tracemark: 그다음 라운드, 셸 실행만", b, p)
        edit(p, 3); b = snap(p); sh(["git", "commit", "-q", "-am", "commit only"], p)
        row("Tracemark: 앞 라운드의 작업을 커밋만", b, p)
        b = snap(p); edit(p, 4); run(p, 5); sh(["git", "commit", "-q", "-m", "path", "app.py"], p)
        row("Tracemark: 경로를 지정한 커밋 (git commit app.py)", b, p)
        b = snap(p); run(p, 6)
        row("Tracemark: 그다음 라운드, 셸 실행만", b, p)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    lines = ["# Stop Hook 지문과 Commit Binder", "",
             "`python scenario/stop_probe.py`의 출력이다(%s). simple ledger의 `git_snapshot()`을 라운드 앞뒤로 불러 견준다. "
             "'바뀜'이면 블록 없는 답에 Stop Hook이 기록을 되묻는다." % git_version, "",
             "| 경우 | 라운드 앞뒤 지문 | 끝난 뒤 작업 트리 | HEAD에 committed/runs.jsonl |", "| --- | --- | --- | --- |"]
    lines += ["| %s | %s | %s | %s |" % r for r in rows]
    text = "\n".join(lines) + "\n"
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
