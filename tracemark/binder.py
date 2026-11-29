"""Evidence Binder: on the next prompt, check the ledger's new Evidence entries against runs.jsonl.

Two checks (first milestone):
  1. citation: the Evidence's '검사한 것' cites at least one run id (X-NN) that exists in runs.jsonl,
     otherwise note "Unbacked".
  2. exit code: a run cited as 통과 must have passed, a run cited as 실패 must have failed,
     otherwise note "불일치".
Notes go through the ledger's adapter path (POST /api/rounds/<R>/commit with author "adapter",
via "tracemark") into the round this prompt opens, so the ledger's code and kinds stay as they are.
The ledger's own UserPromptSubmit hook opens that round in parallel, so the binder waits for it.
"""
import hashlib
import json
import re
import time
import urllib.parse

from . import common

CITE_RE = re.compile(r"\bX-(\d{1,4})\b(?:\s*(?:\(|:)?\s*(통과|실패|PASS|FAIL|pass|fail|passed|failed))?")
FIELD = "검사한 것"
PASS_WORDS = {"통과", "PASS", "pass", "passed"}


def citations(text):
    return [("X-%02d" % int(n), (w or "")) for n, w in CITE_RE.findall(text or "")]


def judge(entry, runs_by_id):
    """Return the note text for one Evidence entry, or None when it is backed."""
    text = (entry.get("fields") or {}).get(FIELD, "")
    cites = citations(text)
    if not cites:
        return "[Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음"
    problems = []
    for rid, word in cites:
        run = runs_by_id.get(rid)
        if run is None:
            problems.append("%s는 runs.jsonl에 없음" % rid)
            continue
        if not word:
            continue
        claimed_pass = word in PASS_WORDS
        if claimed_pass and run.get("status") != "pass":
            problems.append("불일치: %s를 통과로 인용했지만 그 실행은 %s" % (rid, describe(run)))
        elif not claimed_pass and run.get("status") == "pass":
            problems.append("불일치: %s를 실패로 인용했지만 그 실행은 exit 0" % rid)
    if not problems:
        return None
    unknown_only = all("runs.jsonl에 없음" in p for p in problems)
    head = "[Tracemark] Unbacked: " if unknown_only else "[Tracemark] "
    return head + "; ".join(problems)


def describe(run):
    if run.get("status") == "fail":
        return "exit %s로 실패" % run.get("exit_code")
    if run.get("status") == "interrupt":
        return "중단됨"
    if run.get("status") == "error":
        return "셸이 시작되지 않음"
    return run.get("status")


def load_checked(root):
    p = common.state_dir(root) / "checked.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"evidence": {}, "rounds": []}


def save_checked(root, st):
    p = common.state_dir(root) / "checked.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def wait_round(lib, cfg, sid, prompt, used, wait):
    end = time.time() + wait
    while time.time() < end:
        try:
            rid = lib.api(cfg, "GET", "/api/rounds/current?session=" + urllib.parse.quote(sid)).get("round")
            r = lib.api(cfg, "GET", "/api/entries/" + rid) if rid and rid not in used else None
        except lib.LedgerError:
            r = None
        if isinstance(r, dict) and (r.get("prompt") or "") == (prompt or ""):
            return rid
        time.sleep(0.2)
    return None


def bind(data, root=None, wait=20.0):
    """Check unchecked Evidence; returns (notes dict, additionalContext text or None)."""
    root = root or common.project_root(data)
    lib = common.load_ledger_lib(root)
    if lib is None:
        return {}, None
    cfg = lib.load_config()
    try:
        entries = lib.api(cfg, "GET", "/api/entries").get("entries", [])
    except lib.LedgerError:
        return {}, None
    with common.Lock(root, "binder.lock", wait=wait + 10):
        st = load_checked(root)
        todo = [e for e in entries if e.get("kind") == "evidence" and e["id"] not in st["evidence"]]
        if not todo:
            return {}, None
        runs = {r["id"]: r for r in common.read_runs(root) if r.get("id")}
        notes = {}
        for e in todo:
            n = judge(e, runs)
            if n:
                notes[e["id"]] = n
        if notes:
            sid = data.get("session_id") or ""
            rid = wait_round(lib, cfg, sid, data.get("prompt"), set(st["rounds"]), wait)
            if rid is None:
                return {}, "[Tracemark] Ledger 라운드를 찾지 못해 Evidence 대조 결과를 남기지 못함 (다음 프롬프트에 다시 봄)"
            cmds = [{"op": "note", "id": eid, "text": text} for eid, text in notes.items()]
            sub = "tracemark-" + hashlib.sha256(json.dumps([sid, rid, cmds], ensure_ascii=False).encode()).hexdigest()[:16]
            try:
                lib.api(cfg, "POST", "/api/rounds/%s/commit" % rid,
                        {"author": "adapter", "client": "tracemark", "via": "tracemark", "session": sid,
                         "submission": sub, "commands": cmds})
            except lib.LedgerError as err:
                return {}, "[Tracemark] Evidence 대조 결과를 Ledger에 남기지 못함 : %s (다음 프롬프트에 다시 봄)" % err
            st["rounds"].append(rid)
        for e in todo:
            st["evidence"][e["id"]] = "note" if e["id"] in notes else "ok"
        save_checked(root, st)
    if not notes:
        return {}, "[Tracemark] Evidence %s : 인용한 실행 기록과 맞음" % ", ".join(e["id"] for e in todo)
    lines = ["[Tracemark] Evidence 대조 결과 (Ledger에 note로 남김):"]
    lines += ["- %s %s" % (eid, text.replace("[Tracemark] ", "")) for eid, text in notes.items()]
    lines.append("근거 없는 Evidence는 시험을 다시 돌려 그 X-ID를 인용한 Evidence로 새로 남김")
    return notes, "\n".join(lines)
