"""Shared pieces: project paths, the simple ledger's lib, the run log, locking, redaction and git."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

DIR = ".tracemark"
RUNS = "runs.jsonl"
COMMITTED = DIR + "/committed/" + RUNS
SKIP_PREFIXES = (".ledger/", ".tracemark/", ".claude/", ".codex/", ".agents/")
NOWIN = 0x08000000 if os.name == "nt" else 0


def project_root(data=None):
    """The project is the folder Claude Code runs in (CLAUDE_PROJECT_DIR, else the hook's cwd)."""
    data = data if isinstance(data, dict) else {}
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    return Path(root).resolve()


def runs_path(root):
    return root / DIR / RUNS


def state_dir(root):
    p = root / DIR / "state"
    p.mkdir(parents=True, exist_ok=True)
    return p


def log(root, text):
    try:
        with open(state_dir(root) / "hook.log", "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), text))
    except OSError:
        pass


def load_ledger_lib(root):
    """Import the project's own .ledger/lib.py, unchanged, so paths, port and token are the ledger's.
    No bytecode is written, so nothing appears inside .ledger/."""
    path = root / ".ledger" / "lib.py"
    if not path.exists():
        return None
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("ledger_lib", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Lock:
    """A lock file in .tracemark/state/: PostToolUse runs concurrently for parallel tool calls.
    The file holds this holder's token; only the holder removes it. A stale lock is moved aside with an
    atomic rename, so of two waiters only the one whose rename succeeds goes on."""

    def __init__(self, root, name="runs.lock", wait=10.0, stale=30.0):
        self.path = state_dir(root) / name
        self.wait, self.stale = wait, stale
        self.token = "%d-%s" % (os.getpid(), uuid.uuid4().hex)

    def __enter__(self):
        end = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, self.token.encode())
                os.close(fd)
                return self
            except (FileExistsError, PermissionError):
                try:
                    if time.time() - self.path.stat().st_mtime > self.stale:
                        aside = self.path.with_name(self.path.name + ".stale-" + uuid.uuid4().hex)
                        os.rename(self.path, aside)
                        os.unlink(aside)
                        continue
                except OSError:
                    pass
                if time.time() > end:
                    raise TimeoutError("lock %s held too long" % self.path)
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            if self.path.read_text(encoding="utf-8") == self.token:
                self.path.unlink()
        except OSError:
            pass


def read_runs(root, path=None, text=None):
    """(records, number of lines that could not be read) of runs.jsonl, of another run file, or of `text`."""
    out, bad = [], 0
    if text is None:
        p = path or runs_path(root)
        if not p.exists():
            return out, bad
        text = p.read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            bad += 1
    return out, bad


def runs(root):
    return read_runs(root)[0]


def committed_runs(root):
    """The run records the last commit carried (.tracemark/committed/runs.jsonl in the work tree)."""
    return read_runs(root, root / COMMITTED)[0]


def all_runs(root):
    """Committed runs and runs.jsonl together, one record per id (runs.jsonl wins), in id order. A fresh
    clone or CI has only the committed file; a working clone's runs.jsonl holds everything it recorded."""
    out = {r["id"]: r for r in committed_runs(root) if r.get("id")}
    out.update({r["id"]: r for r in runs(root) if r.get("id")})
    return [out[k] for k in sorted(out, key=id_key)]


def next_id(root, records):
    """One more than the largest number ever given: the runs file and a counter in state/ both count,
    so a damaged line or a runs file put back by git never hands out an id twice."""
    nums = [int(r["id"][2:]) for r in records if str(r.get("id", "")).startswith("X-") and r["id"][2:].isdigit()]
    counter = state_dir(root) / "counter"
    try:
        last = int(counter.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        last = 0
    n = max([last] + nums) + 1
    counter.write_text(str(n), encoding="utf-8")
    return "X-%02d" % n


def append_run(root, record):
    p = runs_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


SECRET_WORDS = r"(?:secret|token|passw(?:or)?d|passwd|pwd|pass|api[_-]?key|access[_-]?key|private[_-]?key|credential|auth)"
SECRET_PATTERNS = [
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{6,}"), r"\1 ***"),
    (re.compile(r"(?i)([\"']?[A-Za-z0-9_.-]*" + SECRET_WORDS + r"[A-Za-z0-9_.-]*[\"']?)(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;}]+)"), r"\1\2***"),
    (re.compile(r"(?i)(--?[A-Za-z0-9-]*" + SECRET_WORDS + r"[A-Za-z0-9-]*)(\s+|=)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1\2***"),
    (re.compile(r"(?i)(\bcurl\b[^\n]*?\s(?:-u|--user)(?:\s+|=))(\S+)"), r"\1***"),
    (re.compile(r"(?i)(\bmysql\b[^\n]*?\s-p)(\S+)"), r"\1***"),
    (re.compile(r"(?i)(://)[^/\s:@]+:[^/\s@]+@"), r"\1***:***@"),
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


def git(root, *args, timeout=10, stdin=None):
    try:
        r = subprocess.run(["git", "--no-optional-locks", *args], cwd=root, capture_output=True, timeout=timeout,
                           input=stdin, creationflags=NOWIN)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace")


def head(root):
    out = git(root, "rev-parse", "HEAD")
    return out.strip() if out else None


def changed_files(root):
    """Paths that differ from HEAD when the hook runs (modified, added, deleted, untracked), relative to the
    project, outside the ledger's and Tracemark's own folders. Deleted paths come back as (path, True)."""
    out = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", ".")
    if out is None:
        return []
    prefix = (git(root, "rev-parse", "--show-prefix") or "").strip()
    files, parts, i = {}, out.split("\0"), 0
    while i < len(parts):
        item = parts[i]
        i += 1
        if len(item) < 4:
            continue
        code, path = item[:2], item[3:]
        if code[0] in "RC":
            i += 1
        if prefix and path.startswith(prefix):
            path = path[len(prefix):]
        if path.startswith(SKIP_PREFIXES) or path.endswith("/"):
            continue
        files[path] = "D" in code
    return sorted(files.items())


def blob_hashes(root, changed):
    """{path: git blob id of the working-tree content}; a deleted path or one that could not be hashed maps to
    None, and the second value lists the paths whose hashing failed."""
    paths = [p for p, deleted in changed if not deleted]
    result = {p: None for p, deleted in changed}
    failed = []
    if paths:
        out = git(root, "hash-object", "--stdin-paths", stdin=("\n".join(paths) + "\n").encode("utf-8"))
        ids = out.split() if out is not None else []
        if len(ids) == len(paths):
            result.update(zip(paths, ids))
        else:
            for p in paths:
                one = git(root, "hash-object", "--", p)
                if one and one.strip():
                    result[p] = one.strip()
                else:
                    failed.append(p)
    return result, failed


def ledger_entries(root, data=None):
    """{id: entry} folded from <project>/.ledger/ledger.jsonl (or from `data`, the bytes of such a file) the way the
    ledger's server folds it (add, set with links_add, files_add and fields_set, note), read-only and without the
    server. Unreadable lines are skipped."""
    path = root / ".ledger" / "ledger.jsonl"
    entries = {}
    if data is None:
        if not path.exists():
            return entries
        data = path.read_bytes()
    for line in data.split(b"\n"):
        line = line.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        for ev in (item if isinstance(item, list) else [item]):
            if not isinstance(ev, dict) or "id" not in ev:
                continue
            t, eid = ev.get("ev"), ev["id"]
            if t == "add":
                e = {k: v for k, v in ev.items() if k not in ("ev", "time")}
                e.setdefault("links", [])
                e.setdefault("files", [])
                e.setdefault("fields", {})
                e["notes"] = []
                entries[eid] = e
                continue
            e = entries.get(eid)
            if e is None:
                continue
            if t == "set":
                for k, v in (ev.get("fields") or {}).items():
                    if k in ("links_add", "files_add"):
                        key = k[:-4]
                        e[key] = e[key] + [x for x in v if x not in e[key]]
                    elif k == "fields_set":
                        e["fields"] = dict(e.get("fields") or {}, **v)
                    else:
                        e[k] = v
                e["seq"] = ev.get("seq", e.get("seq"))
            elif t == "note":
                e["notes"].append({"via": ev.get("via"), "text": ev.get("text", "")})
    return entries


def closed_statuses(root):
    """{kind: set of closed statuses} from the project's ledger config (config.json, else config.default.json)."""
    for name in ("config.json", "config.default.json"):
        try:
            cfg = json.loads((root / ".ledger" / name).read_text(encoding="utf-8"))
            return {k["key"]: set(k.get("closed") or []) for k in cfg.get("kinds", []) if "key" in k}
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return {"contract": {"완료", "중단"}, "decision": {"바뀜"}, "work": {"끝"}}


def id_key(eid):
    m = re.match(r"([A-Z]+)-(\d+)$", str(eid))
    return (m.group(1), int(m.group(2))) if m else (str(eid), 0)
