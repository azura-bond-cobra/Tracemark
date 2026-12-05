"""Git hook entry for the Commit Binder: python <Tracemark>/tracemark/githook.py pre-commit|commit-msg|post-commit [file]

Git runs hooks at the top of the work tree, which is the project (install refuses a project that is not).
A hook error never fails the commit: it is logged to .tracemark/state/hook.log and the hook exits 0.
"""
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracemark import commit, common  # noqa: E402


def run(argv):
    name = argv[0] if argv else ""
    root = Path.cwd().resolve()
    if name == "pre-commit":
        commit.write_runs(root)
    elif name == "commit-msg" and len(argv) > 1:
        msg = Path(argv[1])
        commit.add_trailer(root, msg if msg.is_absolute() else root / msg)
    elif name == "post-commit":
        commit.restage(root)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        run(argv)
    except Exception:
        try:
            common.log(Path.cwd().resolve(), "githook %s\n%s" % (" ".join(argv), traceback.format_exc()))
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
