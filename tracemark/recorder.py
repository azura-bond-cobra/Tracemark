"""Run Recorder: one record per shell call, from Claude Code's PostToolUse and PostToolUseFailure hooks.

Success comes from PostToolUse (the tool finished normally, exit 0). Failure comes from PostToolUseFailure:
a command that ran and exited has a line `Exit code N` at the start of `error` (Claude Code may put a line of
its own, such as a timeout notice, before it); `is_interrupt` marks an abort; without an exit code line the
exit code is unknown. The record id (X-01, ...) goes back to the agent through additionalContext, so it can
cite the run in an Evidence entry as `X-03 통과`. The record format is in docs/run_record.md.
"""
import hashlib
import re
from datetime import datetime

from . import common

SHELL_TOOLS = ("Bash", "PowerShell")
EXIT_RE = re.compile(r"^Exit code (-?\d+)\s*$")


def exit_code(text, lines=3):
    """The `Exit code N` among the first lines of an error text: (code, the rest of the text) or (None, text)."""
    parts = text.split("\n")
    for i, line in enumerate(parts[:lines]):
        m = EXIT_RE.match(line.strip())
        if m:
            return int(m.group(1)), "\n".join(parts[:i] + parts[i + 1:])
    return None, text


def outcome(event, data):
    if event == "PostToolUse":
        resp = data.get("tool_response")
        if isinstance(resp, dict):
            out = str(resp.get("stdout") or "") + str(resp.get("stderr") or "")
            if resp.get("interrupted"):
                return "interrupt", None, out
            if (data.get("tool_input") or {}).get("run_in_background"):
                return "background", None, out
            return "pass", 0, out
        text = str(resp or "")
        code, rest = exit_code(text)
        if code is None:
            return "pass", 0, text
        return ("pass" if code == 0 else "fail"), code, rest
    error = str(data.get("error") or "")
    if data.get("is_interrupt"):
        return "interrupt", None, error
    code, rest = exit_code(error)
    if code is None:
        return "error", None, error
    return ("pass" if code == 0 else "fail"), code, rest


TAIL = {
    "fail": "exit %s, 실패. 이 실행을 통과로 인용하지 않음",
    "interrupt": "중단됨. 통과 근거로 쓰지 않음",
    "background": "백그라운드로 시작만 함. 끝난 결과가 아니므로 통과 근거로 쓰지 않음",
    "error": "종료 코드를 얻지 못함. 통과 근거로 쓰지 않음",
}


def record(event, data, root=None):
    """Append the run and return (record, additionalContext text). None when the call is not a shell call."""
    if data.get("tool_name") not in SHELL_TOOLS:
        return None, None
    root = root or common.project_root(data)
    status, code, output = outcome(event, data)
    files, failed = common.blob_hashes(root, common.changed_files(root))
    rec = {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "session": data.get("session_id"),
        "tool_use_id": data.get("tool_use_id"),
        "tool": data.get("tool_name"),
        "event": event,
        "command": common.redact(str((data.get("tool_input") or {}).get("command") or "")),
        "status": status,
        "exit_code": code,
        "output_sha256": hashlib.sha256(output.encode("utf-8", "replace")).hexdigest(),
        "output_lines": len(output.splitlines()),
        "head": common.head(root),
        "files": files,
    }
    if failed:
        rec["hash_failed"] = failed
    with common.Lock(root):
        records, _ = common.read_runs(root)
        same = [r for r in records if r.get("tool_use_id") and r.get("tool_use_id") == rec["tool_use_id"]]
        if same:
            return same[0], None
        rec["id"] = common.next_id(root, records)
        common.append_run(root, rec)
    if status == "pass":
        tail = "exit 0, 통과. Evidence의 '검사한 것'에 `%s 통과`로 인용함" % rec["id"]
    else:
        tail = TAIL[status] % code if status == "fail" else TAIL[status]
    return rec, "[Tracemark] 이 실행을 %s로 기록함 (%s)" % (rec["id"], tail)
