"""Hook entry for Claude Code: python <Tracemark>/tracemark/hook.py post|fail|prompt

post   = PostToolUse (matcher Bash|PowerShell)        -> Run Recorder
fail   = PostToolUseFailure (matcher Bash|PowerShell) -> Run Recorder
prompt = UserPromptSubmit                             -> Evidence Binder

A hook error never stops the agent: it is logged to .tracemark/state/hook.log and the hook exits 0.
"""
import json
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracemark import binder, common, recorder  # noqa: E402

EVENTS = {"post": "PostToolUse", "fail": "PostToolUseFailure", "prompt": "UserPromptSubmit"}


def run():
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    event = EVENTS.get(kind)
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    root = common.project_root(data)
    if event in ("PostToolUse", "PostToolUseFailure"):
        _, text = recorder.record(event, data, root)
    elif event == "UserPromptSubmit":
        _, text = binder.bind(data, root)
    else:
        return
    if text:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}},
                                    ensure_ascii=True))


def main():
    try:
        run()
    except Exception:
        try:
            common.log(common.project_root(), "%s\n%s" % (" ".join(sys.argv[1:]), traceback.format_exc()))
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
