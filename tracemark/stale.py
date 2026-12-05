"""Stale Propagator: does the file content an Evidence entry relied on still hold, and which Contracts need
Evidence again?

Basis of an Evidence: the paths it lists in `files`, plus the test files named in the command of its base run
(a path whose name starts with test, ends with _test.py or sits under a tests/ folder; dotted module names count
as paths). The base run is the newest run the Evidence cites that passed, else the newest it cites at all.
The content each path had at that run comes from the run record: its `files` map when the path differed from
HEAD then, otherwise the blob at the run's HEAD, otherwise "did not exist". The path is Stale when the work tree
holds something else now. Content decides, not commits, so committing what was checked changes nothing.

Evidence states: fresh, stale (with the paths that moved), unknown (no `files`, or no cited run in the records).
A Contract needs Evidence again when an Evidence linked to it is stale on a path that no later fresh Evidence
linked to the same Contract covers. Decisions are out of scope (plan: first to cut).

Stale only shows: the session brief (SessionStart), a note through the ledger's adapter path when an entry turns
stale (Evidence Binder, UserPromptSubmit), `tracemark stale`. `tracemark verify` is the one place that fails.
"""
import re

from . import binder, common

TEST_NAME = re.compile(r"(?:^|/)(?:tests?/.+|test[^/]*|[^/]*_test\.py)$")
TOKEN = re.compile(r"""[^\s"'`;|&<>()]+""")
MODULE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$")


def norm(root, path):
    """A ledger path as a project-relative posix path, or None when it points outside the project."""
    p = str(path or "").strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    if re.match(r"^[A-Za-z]:/|^/", p):
        base = str(root).replace("\\", "/").rstrip("/") + "/"
        if not p.lower().startswith(base.lower()):
            return None
        p = p[len(base):]
    p = p.rstrip("/")
    if not p or p.startswith("../") or p.startswith(common.SKIP_PREFIXES):
        return None
    return p


class Trees:
    """{path: blob id} of a commit, read once per commit (git ls-tree -r, paths relative to the project)."""

    def __init__(self, root):
        self.root, self.cache = root, {}

    def get(self, rev):
        if not rev:
            return {}
        if rev not in self.cache:
            out = common.git(self.root, "ls-tree", "-r", "-z", rev) or ""
            tree = {}
            for item in out.split("\0"):
                meta, _, path = item.partition("\t")
                parts = meta.split()
                if len(parts) == 3 and parts[1] == "blob":
                    tree[path] = parts[2]
            self.cache[rev] = tree
        return self.cache[rev]


def test_paths(run, known):
    """Test files the run's command names, among the paths known at that run."""
    found = []
    for tok in TOKEN.findall(run.get("command") or ""):
        tok = tok.replace("\\", "/")
        while tok.startswith("./"):
            tok = tok[2:]
        cands = [tok]
        if MODULE.match(tok) and not tok.endswith(".py"):
            cands.append(tok.replace(".", "/") + ".py")
        for c in cands:
            if c in known and TEST_NAME.search(c) and c not in found:
                found.append(c)
    return found


def base_run(entry, runs_by_id):
    cited = [rid for rid, _ in binder.citations((entry.get("fields") or {}).get(binder.FIELD, ""))
             if rid in runs_by_id]
    if not cited:
        return None
    cited.sort(key=common.id_key)
    passed = [rid for rid in cited if runs_by_id[rid].get("status") == "pass"]
    return runs_by_id[(passed or cited)[-1]]


def current_hashes(root, paths):
    """{path: blob id of the work-tree file, or None when there is no file}."""
    files = sorted(p for p in paths if (root / p).is_file())
    out = {p: None for p in paths}
    if files:
        res, _ = common.blob_hashes(root, [(p, False) for p in files])
        out.update(res)
    return out


def evaluate(root, entries, runs, rev=None):
    """entries: {id: entry}; runs: run records. Returns {"evidence": {...}, "contracts": {...}}.
    The content now is the work tree's, or with `rev` the content of that commit (tracemark verify)."""
    runs_by_id = {r["id"]: r for r in runs if r.get("id")}
    trees = Trees(root)
    closed = common.closed_statuses(root)
    evidence, bases = {}, {}
    for eid in sorted((k for k, e in entries.items() if e.get("kind") == "evidence"), key=common.id_key):
        e = entries[eid]
        listed = [p for p in (norm(root, f) for f in e.get("files") or []) if p]
        run = base_run(e, runs_by_id)
        if not listed:
            evidence[eid] = {"state": "unknown", "reason": "files 없음", "run": run and run["id"]}
            continue
        if run is None:
            evidence[eid] = {"state": "unknown", "reason": "인용한 실행 기록 없음", "run": None}
            continue
        run_files = run.get("files") or {}
        tree = trees.get(run.get("head"))
        known = set(tree) | set(run_files)
        paths = listed + [p for p in test_paths(run, known) if p not in listed]
        failed = set(run.get("hash_failed") or [])
        base = {}
        for p in paths:
            if p in failed:
                continue
            base[p] = run_files[p] if p in run_files else tree.get(p)
        bases[eid] = (run["id"], base)
        evidence[eid] = {"state": None, "run": run["id"], "paths": sorted(base)}
    wanted = {p for _, b in bases.values() for p in b}
    if rev:
        tree = trees.get(rev)
        now = {p: tree.get(p) for p in wanted}
    else:
        now = current_hashes(root, wanted)
    for eid, (rid, base) in bases.items():
        moved = {p: {"then": h, "now": now[p]} for p, h in sorted(base.items()) if h != now[p]}
        if not base:
            evidence[eid].update(state="unknown", reason="해시를 얻은 경로 없음")
        else:
            evidence[eid].update(state="stale" if moved else "fresh", moved=moved)
    for eid, ev in evidence.items():
        if ev["state"] != "stale":
            continue
        later = [k for k, v in evidence.items() if v["state"] == "fresh" and common.id_key(k) > common.id_key(eid)]
        cover = {p: [k for k in later if p in evidence[k]["paths"]] for p in ev["moved"]}
        ev["superseded_by"] = sorted({k for ks in cover.values() for k in ks}, key=common.id_key) \
            if all(cover.values()) else []
    contracts = {}
    for cid in sorted((k for k, e in entries.items() if e.get("kind") == "contract"), key=common.id_key):
        c = entries[cid]
        linked = [k for k in evidence if cid in (entries[k].get("links") or [])]
        needs = []
        for k in linked:
            ev = evidence[k]
            if ev["state"] != "stale":
                continue
            covered = {p for j in linked if evidence[j]["state"] == "fresh" and common.id_key(j) > common.id_key(k)
                       for p in evidence[j]["paths"]}
            left = [p for p in ev["moved"] if p not in covered]
            if left:
                needs.append({"evidence": k, "paths": left})
        contracts[cid] = {"status": c.get("status"), "closed": c.get("status") in closed.get("contract", set()),
                          "evidence": linked, "needs": needs}
    return {"evidence": evidence, "contracts": contracts}


def describe_moved(moved):
    return ", ".join("%s %s" % (p, "사라짐" if v["now"] is None else ("새로 생김" if v["then"] is None else "바뀜"))
                     for p, v in moved.items())


def signatures(result):
    """{id: text} of what is stale now, by path: a new or changed text is what gets a note. Editing a path that is
    already stale again adds nothing to say, so the content hash is left out."""
    sig = {}
    for eid, ev in result["evidence"].items():
        if ev["state"] == "stale":
            sig[eid] = describe_moved(ev["moved"])
    for cid, c in result["contracts"].items():
        if c["needs"]:
            sig[cid] = "|".join("%s:%s" % (n["evidence"], ",".join(n["paths"])) for n in c["needs"])
    return sig


def note_text(eid, result):
    if eid in result["evidence"]:
        ev = result["evidence"][eid]
        return "[Tracemark] Stale: 기준 실행 %s 뒤로 내용이 바뀜 (%s)" % (ev["run"], describe_moved(ev["moved"]))
    c = result["contracts"][eid]
    return "[Tracemark] Evidence 다시 필요: " + "; ".join(
        "%s의 %s" % (n["evidence"], ", ".join(n["paths"])) for n in c["needs"]) + "가 그 실행 뒤에 바뀜"


def load(root):
    """(entries, runs) from the project's files: ledger.jsonl, runs.jsonl or else committed/runs.jsonl."""
    return common.ledger_entries(root), common.all_runs(root)


def brief(root, limit=12):
    """The session-start text, or None when nothing is stale or unknown."""
    entries, runs = load(root)
    if not entries:
        return None
    res = evaluate(root, entries, runs)
    open_stale = [k for k, v in res["evidence"].items() if v["state"] == "stale" and not v["superseded_by"]]
    needing = [k for k, v in res["contracts"].items() if v["needs"]]
    unknown = [k for k, v in res["evidence"].items() if v["state"] == "unknown"]
    if not open_stale and not needing and not unknown:
        return None
    lines = []
    if open_stale or needing:
        lines.append("[Tracemark] Stale: Evidence가 기댄 파일의 내용이 그 실행 뒤에 바뀜")
        for k in open_stale[:limit]:
            ev = res["evidence"][k]
            lines.append("- %s (%s 기준): %s" % (k, ev["run"], describe_moved(ev["moved"])))
        for k in needing[:limit]:
            c = res["contracts"][k]
            lines.append("- %s [%s] Evidence 다시 필요: %s" % (k, c["status"] or "-", ", ".join(
                "%s의 %s" % (n["evidence"], ", ".join(n["paths"])) for n in c["needs"])))
        more = max(0, len(open_stale) - limit) + max(0, len(needing) - limit)
        if more:
            lines.append("- 그 밖에 %d건 (python -m tracemark stale)" % more)
        lines.append("바뀐 파일의 시험을 다시 돌려 새 X-ID를 인용하고 그 Contract를 links에 둔 Evidence를 남김")
    if unknown:
        lines.append("[Tracemark] Stale 판정 불가 Evidence %d건 (files 없음 또는 인용한 실행 기록 없음): %s"
                     % (len(unknown), ", ".join(unknown[:limit]) + (" ..." if len(unknown) > limit else "")))
    return "\n".join(lines)
