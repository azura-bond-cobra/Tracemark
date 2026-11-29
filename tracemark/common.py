"""Shared pieces: project paths, the simple ledger's lib, the run log, locking, redaction and git."""
import importlib.util
import json
import os
import re
import subprocess
import time
from pathlib import Path

DIR = ".tracemark"
RUNS = "runs.jsonl"
SKIP_PREFIXES = (".ledger/", ".tracemark/", ".claude/", ".codex/", ".agents/")


def project_root(data=None):
    """The project is the folder Claude Code runs in (CLAUDE_PROJECT_DIR, else the hook's cwd)."""
    root = os.environ.get("CLAUDE_PROJECT_DIR") or (data or {}).get("cwd") or os.getcwd()
    return Path(root).resolve()


def runs_path(root):
    return root / DIR / RUNS


def state_dir(root):
    p = root / DIR / "state"
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_ledger_lib(root):
    """Import the project's own .ledger/lib.py, unchanged, so paths, port and token are the ledger's."""
    path = root / ".ledger" / "lib.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("ledger_lib", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Lock:
    """A lock file next to runs.jsonl: PostToolUse runs concurrently for parallel tool calls."""

    def __init__(self, root, name="runs.lock", wait=10.0, stale=30.0):
        self.path = state_dir(root) / name
        self.wait, self.stale = wait, stale

    def __enter__(self):
        end = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > self.stale:
                        self.path.unlink()
                        continue
                except OSError:
                    pass
                if time.time() > end:
                    raise TimeoutError("lock %s held too long" % self.path)
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            self.path.unlink()
        except OSError:
            pass


def read_runs(root):
    p = runs_path(root)
    out = []
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def append_run(root, record):
    p = runs_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


SECRET_PATTERNS = [
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 ***"),
    (re.compile(r"(?i)\b([A-Za-z0-9_]*(?:api[_-]?key|secret|token|password|passwd|pwd))(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1\2***"),
    (re.compile(r"\b(sk|pk|rk)-[A-Za-z0-9_-]{16,}"), r"\1-***"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "gh*_***"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AKIA***"),
]


def redact(text):
    if not text:
        return text
    for pat, rep in SECRET_PATTERNS:
        text = pat.sub(rep, text)
    home = os.path.expanduser("~")
    for h in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        if h and len(h) > 3:
            text = re.sub(re.escape(h), "~", text, flags=re.IGNORECASE)
    return text


def git(root, *args, timeout=10):
    try:
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=timeout,
                           creationflags=0x08000000 if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace")


def head(root):
    out = git(root, "rev-parse", "HEAD")
    return out.strip() if out else None


def changed_files(root):
    """Files that differ from HEAD (modified, added, untracked), outside the ledger's and our own folders."""
    out = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if out is None:
        return []
    files, parts, i = [], out.split("\0"), 0
    while i < len(parts):
        item = parts[i]
        i += 1
        if len(item) < 4:
            continue
        code, path = item[:2], item[3:]
        if code[0] in "RC":
            i += 1
        if "D" in code or path.startswith(SKIP_PREFIXES):
            continue
        files.append(path)
    return sorted(set(files))


def blob_hashes(root, paths):
    """git blob ids of the working-tree contents, the same ids git would store."""
    if not paths:
        return {}
    out = git(root, "hash-object", "--", *paths)
    if out is None:
        return {}
    ids = out.split()
    return dict(zip(paths, ids)) if len(ids) == len(paths) else {}
