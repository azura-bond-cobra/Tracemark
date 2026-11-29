"""Hook entry for Claude Code: python <Tracemark>/tracemark/hook.py post|fail|prompt

post   = PostToolUse (matcher Bash|PowerShell)        -> Run Recorder
fail   = PostToolUseFailure (matcher Bash|PowerShell) -> Run Recorder
prompt = UserPromptSubmit                             -> Evidence Binder

A hook error never stops the agent: it is logged to .tracemark/state/hook.log and the hook exits 0.
"""
import json
import sys
import traceback
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracemark import binder, common, recorder  # noqa: E402

EVENTS = {"post": "PostToolUse", "fail": "PostToolUseFailure", "prompt": "UserPromptSubmit"}


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    event = EVENTS.get(kind)
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    root = common.project_root(data)
    try:
        if event in ("PostToolUse", "PostToolUseFailure"):
            _, text = recorder.record(event, data, root)
        elif event == "UserPromptSubmit":
            _, text = binder.bind(data, root)
        else:
            return 0
    except Exception:
        log = common.state_dir(root) / "hook.log"
        with open(log, "a", encoding="utf-8") as f:
            f.write("%s %s\n%s\n" % (datetime.now().isoformat(timespec="seconds"), kind, traceback.format_exc()))
        return 0
    if text:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}},
                                    ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
