"""Commit Binder: ties each commit to the run records and the ledger entries it touches, from git hooks.

pre-commit   writes every run record (already redacted by the Run Recorder) to .tracemark/committed/runs.jsonl
             and stages it, so the commit carries the runs made up to that point. CI and `tracemark verify`
             read this file; .tracemark/runs.jsonl itself stays out of git.
commit-msg   adds a `Ledger-Refs: C-01, E-03` trailer naming the ledger entries the commit's files belong to
             (`Ledger-Refs: none` when they belong to none).
post-commit  stages the committed run file again: a path-limited commit (`git commit <path>`) is built in a
             temporary index, so without this the real index would show the file as deleted and untracked.

The file is written at pre-commit because commit-msg runs after the tree is built (too late to add a file).
Why committing it does not make the ledger's Stop hook ask for more records: any commit already changes
HEAD, which is part of the snapshot the Stop hook compares (see docs/milestone2.md).
A commit made with --no-verify skips pre-commit and commit-msg; `tracemark verify` reports it.
No hook here ever fails a commit: errors go to .tracemark/state/hook.log.
"""
import json
from pathlib import Path

from . import common

COMMITTED = common.COMMITTED
TRAILER = "Ledger-Refs"
NONE = "none"


def committed_path(root):
    return root / COMMITTED


def runs_text(records):
    records = sorted((r for r in records if r.get("id")), key=lambda r: common.id_key(r["id"]))
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)


def write_runs(root):
    """pre-commit: refresh and stage the committed run file. Returns the number of records written,
    or None when the project has no run log yet."""
    if not common.runs_path(root).exists():
        return None
    records, _ = common.read_runs(root)
    text = runs_text(records)
    p = committed_path(root)
    old = p.read_text(encoding="utf-8") if p.exists() else None
    if old != text:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if common.git(root, "add", "--", COMMITTED) is None:
        common.log(root, "commit: git add %s failed" % COMMITTED)
    return text.count("\n")


def restage(root):
    """post-commit: put the committed run file in the real index when HEAD has it."""
    if committed_path(root).exists() and common.git(root, "cat-file", "-e", "HEAD:" + COMMITTED) is not None:
        common.git(root, "add", "--", COMMITTED)


def staged_files(root):
    """Paths the commit being made changes, outside the ledger's and Tracemark's own folders."""
    out = common.git(root, "diff", "--cached", "--name-only", "-z", "--no-renames")
    if out is None:
        return []
    return sorted(p for p in out.split("\0") if p and not p.startswith(common.SKIP_PREFIXES))


def refs(root, paths):
    """Ledger entries the paths belong to: for each path the newest Evidence that lists it in `files`, the open
    Contracts that list it, and the open Contracts those Evidence entries support (`links`)."""
    paths = set(paths)
    if not paths:
        return []
    entries = common.ledger_entries(root)
    closed = common.closed_statuses(root)

    def is_open(e):
        return e.get("status") not in closed.get(e.get("kind"), set())

    newest = {}
    for e in entries.values():
        if e.get("kind") != "evidence":
            continue
        for p in paths.intersection(e.get("files") or []):
            if p not in newest or e.get("seq", 0) > newest[p].get("seq", 0):
                newest[p] = e
    out = {e["id"] for e in newest.values()}
    for e in entries.values():
        if e.get("kind") == "contract" and is_open(e) and paths.intersection(e.get("files") or []):
            out.add(e["id"])
    for ev in newest.values():
        for link in ev.get("links") or []:
            c = entries.get(link)
            if c and c.get("kind") == "contract" and is_open(c):
                out.add(link)
    return sorted(out, key=common.id_key)


def add_trailer(root, msg_file):
    """commit-msg: add or replace the Ledger-Refs trailer. Returns the ids written. A commit whose files belong to
    no entry still gets `Ledger-Refs: none`, so a commit without the trailer is one that skipped the Commit Binder
    (--no-verify, a clone without install), which `tracemark verify` reports."""
    ids = refs(root, staged_files(root))
    done = common.git(root, "interpret-trailers", "--in-place", "--if-exists", "replace",
                      "--trailer", "%s: %s" % (TRAILER, ", ".join(ids) or NONE), str(msg_file))
    if done is None:
        common.log(root, "commit: interpret-trailers failed on %s" % msg_file)
    return ids


def read_trailer(message):
    """The ids of the Ledger-Refs trailer in a commit message, or None when there is none."""
    for line in reversed((message or "").splitlines()):
        if line.startswith(TRAILER + ":"):
            return [x.strip() for x in line.split(":", 1)[1].split(",") if x.strip() and x.strip() != NONE]
    return None


HOOK_SCRIPT = """#!/bin/sh
# Tracemark Commit Binder ({name}). Written by `python -m tracemark install`; the Python and the hook script
# come from this clone's git config (tracemark.python, tracemark.hook), so no local path is committed.
# Without them (a fresh clone before install) the hook does nothing.
py=$(git config --get tracemark.python) || exit 0
hook=$(git config --get tracemark.hook) || exit 0
"$py" "$hook" {name} "$@"
exit 0
"""
HOOK_NAMES = ("pre-commit", "commit-msg", "post-commit")
HOOKS_DIR = ".githooks"
MARK = "Tracemark Commit Binder"


def install_git_hooks(project, python, hook):
    """Put the three hooks in <project>/.githooks and point core.hooksPath at it. Returns a list of messages.
    Refuses (and says why) when the project is not the top of a git repository, when core.hooksPath already
    points elsewhere, when .git/hooks holds active hooks that core.hooksPath would switch off, or when
    .githooks already has a hook of the same name that is not Tracemark's."""
    project = Path(project).resolve()
    top = common.git(project, "rev-parse", "--show-toplevel")
    if top is None or Path(top.strip()).resolve() != project:
        return ["git hooks: %s is not the top of a git repository; Commit Binder not installed" % project]
    current = (common.git(project, "config", "--get", "core.hooksPath") or "").strip()
    if current and current != HOOKS_DIR:
        return ["git hooks: core.hooksPath is already %s; Commit Binder not installed" % current]
    if not current:
        gitdir = Path((common.git(project, "rev-parse", "--git-path", "hooks") or ".git/hooks").strip())
        gitdir = gitdir if gitdir.is_absolute() else project / gitdir
        active = sorted(p.name for p in gitdir.glob("*") if p.is_file() and not p.name.endswith(".sample"))
        if active:
            return ["git hooks: %s has active hooks (%s) that core.hooksPath would switch off; Commit Binder not "
                    "installed" % (gitdir, ", ".join(active))]
    d = project / HOOKS_DIR
    for name in HOOK_NAMES:
        p = d / name
        if p.exists() and MARK not in p.read_text(encoding="utf-8", errors="replace"):
            return ["git hooks: %s exists and is not Tracemark's; Commit Binder not installed" % p]
    d.mkdir(exist_ok=True)
    for name in HOOK_NAMES:
        p = d / name
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(HOOK_SCRIPT.format(name=name))
        p.chmod(0o755)
    common.git(project, "config", "core.hooksPath", HOOKS_DIR)
    common.git(project, "config", "tracemark.python", python)
    common.git(project, "config", "tracemark.hook", hook)
    return ["installed git hooks %s in %s (core.hooksPath)" % (", ".join(HOOK_NAMES), d)]
