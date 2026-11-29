"""Run Recorder: one record per shell call, from Claude Code's PostToolUse and PostToolUseFailure hooks.

Success comes from PostToolUse (the tool finished normally, exit 0). Failure comes from PostToolUseFailure:
the first line of `error` is `Exit code N` when the command ran and exited; `is_interrupt` marks an abort;
any other error means the shell itself did not start. The record id (X-01, ...) goes back to the agent
through additionalContext, so it can cite the run in an Evidence entry as `X-03 통과`.
"""
import hashlib
import re
from datetime import datetime

from . import common

SHELL_TOOLS = ("Bash", "PowerShell")
EXIT_RE = re.compile(r"^Exit code (-?\d+)\s*$")


def outcome(event, data):
    if event == "PostToolUse":
        resp = data.get("tool_response")
        if isinstance(resp, dict):
            out = (resp.get("stdout") or "") + (resp.get("stderr") or "")
            if resp.get("interrupted"):
                return "interrupt", None, out
        else:
            out = str(resp or "")
        return "pass", 0, out
    error = str(data.get("error") or "")
    if data.get("is_interrupt"):
        return "interrupt", None, error
    first, _, rest = error.partition("\n")
    m = EXIT_RE.match(first.strip())
    if m:
        code = int(m.group(1))
        return ("pass" if code == 0 else "fail"), code, rest
    return "error", None, error


def record(event, data, root=None):
    """Append the run and return (record, additionalContext text). None when the call is not a shell call."""
    if data.get("tool_name") not in SHELL_TOOLS:
        return None, None
    root = root or common.project_root(data)
    status, code, output = outcome(event, data)
    files = common.changed_files(root)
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
        "output_tail": common.redact(output.strip()[-300:]),
        "head": common.head(root),
        "files": common.blob_hashes(root, files),
    }
    with common.Lock(root):
        runs = common.read_runs(root)
        same = [r for r in runs if r.get("tool_use_id") and r.get("tool_use_id") == rec["tool_use_id"]]
        if same:
            return same[0], None
        rec["id"] = "X-%02d" % (len(runs) + 1)
        common.append_run(root, rec)
    if status == "pass":
        tail = "exit 0, 통과. Evidence의 '검사한 것'에 `%s 통과`로 인용함" % rec["id"]
    elif status == "fail":
        tail = "exit %d, 실패. 이 실행을 통과로 인용하지 않음" % code
    elif status == "interrupt":
        tail = "중단됨. 통과 근거로 쓰지 않음"
    else:
        tail = "셸이 시작되지 않음. 통과 근거로 쓰지 않음"
    return rec, "[Tracemark] 이 실행을 %s로 기록함 (%s)" % (rec["id"], tail)
