"""Evidence Binder: on the next prompt, check the ledger's new or changed Evidence entries against runs.jsonl.

Two checks (first milestone):
  1. citation: the Evidence's '검사한 것' cites at least one run id (X-NN) that exists in runs.jsonl,
     otherwise note "Unbacked".
  2. exit code: what the text says about each cited run must match the run. A citation claims a pass unless
     the words next to it say it failed ("실패", "fail"; "실패 없이", "실패 0건" still claim a pass). A pass
     claim on a run that did not pass, or a failure claim on a run that passed, gets a "불일치" note.
Two more checks need the other ledger entries (week 5 of the plan):
  3. reuse: a run another Evidence from an earlier round already cited as a pass does not count as backing.
     When every run the Evidence cites as a pass is such a run, it gets "재사용". Naming an old run next to a new
     one (for context) is fine. Evidence written in the same round may share one run: one test run can back
     several claims.
  4. registered test command: when a Contract the Evidence links names its test command in "Done when"
     (in backticks, or else a command that starts with a known runner such as python, pytest or npm), at least one
     run that the Evidence cites as a pass, that passed and that is not reused, must have run that command
     ("등록 시험 명령 아님"). Contracts without one are not checked.
The same pass asks the Stale Propagator (stale.py) what is stale now and notes each Evidence or Contract whose
stale paths are new since its last note.
Notes go through the ledger's adapter path (POST /api/rounds/<R>/commit with author "adapter",
via "tracemark", at most 20 commands per commit) into the round this prompt opens. The ledger's own
UserPromptSubmit hook opens that round in parallel, so the binder waits for it.
"""
import hashlib
import json
import re
import time
import urllib.parse

from . import common

ID_RE = re.compile(r"(?<![A-Za-z0-9])X-(\d{1,4})(?!\d)")
FIELD = "검사한 것"
PASS_RE = re.compile(r"통과|성공|\bpass(?:ed|es)?\b|\bok\b|\bsucceed(?:ed|s)?\b", re.I)
FAIL_RE = re.compile(r"실패|\bfail(?:ed|s|ure)?\b|\berror\b|오류", re.I)
NEG_FAIL_RE = re.compile(r"(?:실패|오류|\bfail(?:ed|s|ures?)?\b|\berrors?\b)\s*(?:없이|없음|없고|없었|0\s*건|0\s*개|[:=]?\s*0\b)"
                         r"|\b(?:0|no|zero)\s+(?:fail(?:ed|s|ures?)?|errors?)\b|실패\s*(?:하지|한\s*것)\s*(?:않|없)", re.I)
CLAUSE_END = re.compile(r"[.;\n]|(?<!\d),\s|(?<![A-Za-z0-9])X-\d")
PROTOCOL = 1
MAX_COMMANDS = 20
DONE = "Done when"
RUNNERS = ("python", "pytest", "uv", "npm", "npx", "pnpm", "yarn", "node", "bun", "deno", "cargo", "dotnet", "mvn",
           "gradle", "ctest", "tox", "nox", "go", "make")
LOOSE_RUNNERS = RUNNERS[:-2] + ("python3", "py")   # without backticks "go" and "make" are too often plain words
TICK = re.compile(r"`([^`\n]+)`")
LOOSE = re.compile(r"(?<![\w./\\-])(?:%s)(?:\.exe)?\s[^\n`;,가-힣]*" % "|".join(LOOSE_RUNNERS), re.I)
TRAILING = {"pass", "passes", "passed", "passing", "succeed", "succeeds", "succeeded", "green", "ok", "works", "cleanly"}
CMD_TOKEN = re.compile(r"""[^\s"'`;|&()]+""")
PYTHON_NAME = re.compile(r"^(?:python[\d.]*w?|py)$")


def citations(text):
    """[(run id, claim)] where claim is "pass" or "fail", read from the clause that follows each id."""
    text = text or ""
    out = []
    for m in ID_RE.finditer(text):
        rest = text[m.end():]
        end = CLAUSE_END.search(rest)
        clause = rest[:end.start()] if end else rest
        claim = "pass"
        if FAIL_RE.search(clause) and not NEG_FAIL_RE.search(clause) and not PASS_RE.search(clause):
            claim = "fail"
        out.append(("X-%02d" % int(m.group(1)), claim))
    return out


def cmd_tokens(command):
    """A command as comparable tokens: quotes dropped, \\ as /, no leading ./, any Python interpreter (a path,
    python3, py, python.exe) as `python`, a runner's path as its name, and `python -m pytest` as `pytest`."""
    toks = []
    for t in CMD_TOKEN.findall(command or ""):
        t = t.replace("\\", "/")
        while t.startswith("./"):
            t = t[2:]
        name = t.rsplit("/", 1)[-1].lower()
        name = name[:-4] if name.endswith(".exe") else name
        if PYTHON_NAME.match(name):
            t = "python"
        elif name in RUNNERS:
            t = name
        toks.append(t)
    out, i = [], 0
    while i < len(toks):
        if toks[i:i + 3] == ["python", "-m", "pytest"]:
            out.append("pytest")
            i += 3
        else:
            out.append(toks[i])
            i += 1
    return out


def registered(contract):
    """Test commands a Contract's "Done when" names: the backticked commands that start with a runner, or, when
    there are none, the commands in the text that start with one (cut at Korean text, ; or , and at trailing
    words such as "passes")."""
    text = (contract.get("fields") or {}).get(DONE) or ""
    found = [m.strip() for m in TICK.findall(text) if (cmd_tokens(m) or [""])[0] in RUNNERS]
    if found:
        return found
    for m in LOOSE.finditer(text):
        words = m.group(0).strip().rstrip(".:").split()
        while words and words[-1].lower().strip(".:!") in TRAILING:
            words.pop()
        if len(words) > 1 and (words[1].startswith("-") or re.match(r"[A-Za-z_]", words[1])):
            found.append(" ".join(words))
    return found


def ran(command, wanted):
    """True when the run's command contains the registered command's tokens in a row. Options (tokens starting with
    -, except -m) are left out on both sides, so `-v` or `-q` added or dropped does not matter."""
    have, want = ([t for t in cmd_tokens(c) if t == "-m" or not t.startswith("-")] for c in (command, wanted))
    return bool(want) and any(have[i:i + len(want)] == want for i in range(len(have) - len(want) + 1))


def origin(entry):
    """The round an entry was added in, when the ledger says."""
    return entry.get("round") or (entry.get("touched") or [None])[0]


def reused(entry, cites, entries):
    """{run id: earlier Evidence} for the runs this Evidence cites as a pass that an earlier Evidence from another
    round already cited as a pass."""
    mine = {rid for rid, claim in cites if claim == "pass"}
    here, eid = origin(entry), entry.get("id")
    first = {}
    for k in sorted((k for k, e in entries.items() if e.get("kind") == "evidence" and k != eid
                     and (eid is None or common.id_key(k) < common.id_key(eid))), key=common.id_key):
        if here is not None and origin(entries[k]) == here:
            continue
        for rid, claim in citations((entries[k].get("fields") or {}).get(FIELD, "")):
            if claim == "pass" and rid in mine:
                first.setdefault(rid, k)
    return first


def short(command, n=60):
    command = " ".join((command or "").split())
    return command if len(command) <= n else command[:n - 3] + "..."


def unregistered(entry, cites, runs_by_id, entries):
    """The note part when no passing run the Evidence cites as a pass ran a linked Contract's test command."""
    wanted = [(c, cmd) for c in entry.get("links") or [] if (entries.get(c) or {}).get("kind") == "contract"
              for cmd in registered(entries[c])]
    passed = [runs_by_id[rid] for rid, claim in cites
              if claim == "pass" and runs_by_id.get(rid, {}).get("status") == "pass"]
    if not wanted or not passed or any(ran(r.get("command"), cmd) for r in passed for _, cmd in wanted):
        return None
    return "등록 시험 명령 아님: 통과로 인용한 %s가 %s의 Done when 명령을 돌리지 않음" % (
        ", ".join("%s(`%s`)" % (r["id"], short(r.get("command"))) for r in passed),
        ", ".join("%s `%s`" % (c, cmd) for c, cmd in wanted))


def judge(entry, runs_by_id, entries=None):
    """Return the note text for one Evidence entry, or None when it is backed. With `entries` ({id: entry}, the
    whole ledger) the reuse and registered-command checks run too."""
    text = (entry.get("fields") or {}).get(FIELD, "")
    cites = citations(text)
    if not cites:
        return "[Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음"
    problems, unknown = [], 0
    for rid, claim in cites:
        run = runs_by_id.get(rid)
        if run is None:
            unknown += 1
            problems.append("%s는 runs.jsonl에 없음" % rid)
        elif claim == "pass" and run.get("status") != "pass":
            problems.append("불일치: %s를 통과 근거로 인용했지만 그 실행은 %s" % (rid, describe(run)))
        elif claim == "fail" and run.get("status") == "pass":
            problems.append("불일치: %s를 실패로 인용했지만 그 실행은 exit 0" % rid)
    if entries is not None:
        # A run another Evidence already used does not count as backing here; mentioning it for context is fine
        # as long as a run of this Evidence's own is cited as a pass.
        used = reused(entry, cites, entries)
        own = [(rid, claim) for rid, claim in cites if not (claim == "pass" and rid in used)]
        if used and not any(claim == "pass" for _, claim in own):
            problems += ["재사용: %s는 %s가 이미 통과 근거로 인용함" % (rid, k) for rid, k in
                         sorted(used.items(), key=lambda x: common.id_key(x[0]))]
        miss = unregistered(entry, own, runs_by_id, entries)
        if miss:
            problems.append(miss)
    if not problems:
        return None
    head = "[Tracemark] Unbacked: " if unknown == len(problems) else "[Tracemark] "
    return head + "; ".join(problems)


def describe(run):
    return {"fail": "exit %s로 실패" % run.get("exit_code"), "interrupt": "중단됨", "error": "종료 코드를 얻지 못함",
            "background": "백그라운드로 시작만 함"}.get(run.get("status"), str(run.get("status")))


def digest(entry):
    return hashlib.sha256(((entry.get("fields") or {}).get(FIELD, "")).encode("utf-8")).hexdigest()[:16]


def load_checked(root):
    p = common.state_dir(root) / "checked.json"
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st.setdefault("evidence", {})
    st.setdefault("rounds", [])
    return st


def save_checked(root, st):
    p = common.state_dir(root) / "checked.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def call(lib, cfg, method, path, body=None, wait=8.0):
    """lib.api, retried while the server is unreachable (the ledger's hook may be starting it)."""
    end = time.time() + wait
    while True:
        try:
            return lib.api(cfg, method, path, body)
        except lib.Unreachable:
            if time.time() > end:
                raise
            time.sleep(0.4)


def wait_round(lib, cfg, sid, prompt, used, wait):
    end = time.time() + wait
    while time.time() < end:
        try:
            rid = call(lib, cfg, "GET", "/api/rounds/current?session=" + urllib.parse.quote(sid)).get("round")
            r = call(lib, cfg, "GET", "/api/entries/" + rid) if rid and rid not in used else None
        except lib.LedgerError:
            r = None
        if isinstance(r, dict) and (r.get("prompt") or "") == (prompt or ""):
            return rid
        time.sleep(0.2)
    return None


def already_noted(entry, text):
    return any(n.get("via") == "tracemark" and n.get("text") == text for n in entry.get("notes") or [])


def bind(data, root=None, wait=20.0):
    """Check new or changed Evidence; returns (notes dict, additionalContext text or None)."""
    root = root or common.project_root(data)
    lib = common.load_ledger_lib(root)
    if lib is None:
        return {}, None
    cfg = lib.load_config()
    try:
        if call(lib, cfg, "GET", "/api/capabilities").get("protocol") != PROTOCOL:
            return {}, "[Tracemark] Ledger 서버의 protocol이 %d이 아니어서 대조 결과를 쓰지 않음" % PROTOCOL
        entries = call(lib, cfg, "GET", "/api/entries").get("entries", [])
    except lib.LedgerError as err:
        common.log(root, "binder: ledger unreachable: %s" % err)
        return {}, "[Tracemark] Ledger 서버에 닿지 않아 Evidence 대조를 다음 프롬프트로 미룸"
    from . import stale
    with common.Lock(root, "binder.lock", wait=wait + 20):
        st = load_checked(root)
        st.setdefault("stale", {})
        todo = [e for e in entries if e.get("kind") == "evidence"
                and st["evidence"].get(e["id"], {}).get("digest") != digest(e)]
        by_id = {e["id"]: e for e in entries}
        runs = {r["id"]: r for r in common.all_runs(root)}
        notes, before = {}, set()
        for e in todo:
            n = judge(e, runs, by_id)
            if n and already_noted(e, n):
                before.add(e["id"])
            elif n:
                notes[e["id"]] = n
        res = stale.evaluate(root, by_id, list(runs.values()))
        stale_notes = {}
        for k, s in stale.signatures(res).items():
            if st["stale"].get(k) == s:
                continue
            text = stale.note_text(k, res)
            if already_noted(by_id[k], text):
                st["stale"][k] = s
            else:
                stale_notes[k] = (s, text)
        if not todo and not stale_notes:
            save_checked(root, st)
            return {}, None
        pairs = list(notes.items()) + [(k, text) for k, (_, text) in stale_notes.items()]
        sent = []
        if pairs:
            sid = data.get("session_id") or ""
            rid = wait_round(lib, cfg, sid, data.get("prompt"), set(st["rounds"]), wait)
            if rid is None:
                common.log(root, "binder: no round for session %s" % sid)
                save_checked(root, st)
                return {}, "[Tracemark] Ledger 라운드를 찾지 못해 Evidence 대조 결과를 남기지 못함 (다음 프롬프트에 다시 봄)"
            for i in range(0, len(pairs), MAX_COMMANDS):
                cmds = [{"op": "note", "id": eid, "text": text} for eid, text in pairs[i:i + MAX_COMMANDS]]
                sub = "tracemark-" + hashlib.sha256(json.dumps([sid, rid, cmds], ensure_ascii=False).encode()).hexdigest()[:16]
                try:
                    call(lib, cfg, "POST", "/api/rounds/%s/commit" % rid,
                         {"author": "adapter", "client": "tracemark", "via": "tracemark", "session": sid,
                          "submission": sub, "commands": cmds})
                except lib.LedgerError as err:
                    common.log(root, "binder: commit failed: %s" % err)
                    break
                sent += pairs[i:i + MAX_COMMANDS]
            if sent:
                st["rounds"].append(rid)
        sent_ev = [eid for eid, text in sent if notes.get(eid) == text]
        sent_stale = [eid for eid, text in sent if eid in stale_notes and stale_notes[eid][1] == text]
        for k in sent_stale:
            st["stale"][k] = stale_notes[k][0]
        for e in todo:
            if e["id"] in notes and e["id"] not in sent_ev:
                continue
            st["evidence"][e["id"]] = {"digest": digest(e), "result": "note" if e["id"] in notes or e["id"] in before else "ok"}
        save_checked(root, st)
    lines = []
    if sent_ev:
        lines.append("[Tracemark] Evidence 대조 결과 (Ledger에 note로 남김):")
        lines += ["- %s %s" % (eid, notes[eid].replace("[Tracemark] ", "")) for eid in sent_ev]
        lines.append("근거 없는 Evidence는 Contract의 Done when 시험을 다시 돌려 새 X-ID를 인용한 Evidence로 새로 남김")
    if sent_stale:
        lines.append("[Tracemark] Stale 새로 생김 (Ledger에 note로 남김):")
        lines += ["- %s %s" % (k, stale_notes[k][1].replace("[Tracemark] ", "")) for k in sent_stale]
        lines.append("바뀐 파일의 시험을 다시 돌려 새 X-ID를 인용하고 그 Contract를 links에 둔 Evidence를 남김")
    if len(sent) < len(pairs):
        lines.append("[Tracemark] 대조 결과 %d건을 Ledger에 남기지 못함 (다음 프롬프트에 다시 보냄)" % (len(pairs) - len(sent)))
    ok = [e["id"] for e in todo if e["id"] not in notes and e["id"] not in before]
    if ok:
        lines.append("[Tracemark] Evidence %s : 인용한 실행 기록과 맞음" % ", ".join(ok))
    return {k: notes[k] for k in sent_ev}, "\n".join(lines) or None
