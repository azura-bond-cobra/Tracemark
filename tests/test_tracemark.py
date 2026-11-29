import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tracemark import binder, cli, common, recorder  # noqa: E402


def git_project():
    d = Path(tempfile.mkdtemp(prefix="tm-test-"))
    for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@localhost"]):
        subprocess.run(["git", *args], cwd=d, check=True)
    (d / "a.py").write_text("x = 1\n", encoding="utf-8")
    (d / "gone.py").write_text("y = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=d, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=d, check=True)
    return d


class OutcomeTest(unittest.TestCase):
    def test_post_tool_use_is_pass(self):
        self.assertEqual(recorder.outcome("PostToolUse", {"tool_response": {"stdout": "ok", "stderr": ""}})[:2], ("pass", 0))

    def test_post_tool_use_text_with_exit_code(self):
        self.assertEqual(recorder.outcome("PostToolUse", {"tool_response": "Exit code 1\nboom"})[:2], ("fail", 1))

    def test_background_start_is_not_a_pass(self):
        data = {"tool_input": {"command": "x", "run_in_background": True}, "tool_response": {"stdout": ""}}
        self.assertEqual(recorder.outcome("PostToolUse", data)[0], "background")

    def test_exit_code_line(self):
        self.assertEqual(recorder.outcome("PostToolUseFailure", {"error": "Exit code 3\nboom"}), ("fail", 3, "boom"))

    def test_exit_code_after_a_notice_line(self):
        st = recorder.outcome("PostToolUseFailure", {"error": "Command timed out after 2m 0s\nExit code 143\n"})
        self.assertEqual(st[:2], ("fail", 143))

    def test_interrupt(self):
        self.assertEqual(recorder.outcome("PostToolUseFailure", {"error": "x", "is_interrupt": True})[0], "interrupt")

    def test_no_exit_code(self):
        self.assertEqual(recorder.outcome("PostToolUseFailure", {"error": "spawn failed"})[:2], ("error", None))


class RedactTest(unittest.TestCase):
    SECRETS = ["Authorization: Bearer abcdefghijkl", "API_KEY=s3cr3tvalue", "sk-abcdefghijklmnopqrstu",
               "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI", "SECRET_KEY=hidden1", "TOKEN_VALUE=hidden2", "DB_PASS=hidden3",
               "--password hunter2", "--token abc123zz", "mysql -u root -pSECRETPW db", "curl -u user:pa55 http://x",
               "https://bob:pa55word@host/x", '{"password": "x1y2z3"}', "Authorization: Basic dXNlcjpwYXNz"]
    LEAK = ["abcdefghijkl", "s3cr3tvalue", "abcdefghijklmnopqrstu", "wJalrXUtnFEMI", "hidden1", "hidden2", "hidden3",
            "hunter2", "abc123zz", "SECRETPW", "user:pa55", "pa55word", "x1y2z3", "dXNlcjpwYXNz"]

    def test_secrets(self):
        for text, leak in zip(self.SECRETS, self.LEAK):
            self.assertNotIn(leak, common.redact(text), text)

    def test_ordinary_text_kept(self):
        self.assertEqual(common.redact("python -m unittest -q test_tank"), "python -m unittest -q test_tank")

    def test_home(self):
        self.assertTrue(common.redact(os.path.expanduser("~") + "/x").startswith("~"))


class RecordTest(unittest.TestCase):
    def test_ids_hashes_and_dedup(self):
        d = git_project()
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        (d / "gone.py").unlink()
        data = {"tool_name": "Bash", "tool_input": {"command": "python a.py"}, "tool_use_id": "t1", "session_id": "s"}
        rec, text = recorder.record("PostToolUse", dict(data, tool_response={"stdout": ""}), d)
        self.assertEqual(rec["id"], "X-01")
        self.assertIn("X-01", text)
        blob = subprocess.run(["git", "hash-object", "a.py"], cwd=d, capture_output=True, text=True).stdout.strip()
        self.assertEqual(rec["files"], {"a.py": blob, "gone.py": None})
        again, _ = recorder.record("PostToolUse", dict(data, tool_response={"stdout": ""}), d)
        self.assertEqual(again["id"], "X-01")
        self.assertEqual(len(common.runs(d)), 1)

    def test_tracemark_folder_not_in_files(self):
        d = git_project()
        recorder.record("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": "a",
                                        "tool_response": {"stdout": ""}}, d)
        rec, _ = recorder.record("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": "b",
                                                 "tool_response": {"stdout": ""}}, d)
        self.assertEqual(rec["files"], {})

    def test_parallel_calls_get_distinct_ids(self):
        d = git_project()

        def one(i):
            return recorder.record("PostToolUse", {"tool_name": "PowerShell", "tool_input": {"command": "echo %d" % i},
                                                   "tool_use_id": "p%d" % i, "tool_response": {"stdout": ""}}, d)[0]["id"]
        with ThreadPoolExecutor(8) as ex:
            ids = list(ex.map(one, range(16)))
        self.assertEqual(sorted(ids), ["X-%02d" % i for i in range(1, 17)])

    def test_ids_never_reused(self):
        d = git_project()
        for i in range(3):
            recorder.record("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": "r%d" % i,
                                            "tool_response": {"stdout": ""}}, d)
        common.runs_path(d).write_text('{"id": "X-01"}\n{broken\n', encoding="utf-8")
        rec, _ = recorder.record("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": "r9",
                                                 "tool_response": {"stdout": ""}}, d)
        self.assertEqual(rec["id"], "X-04")

    def test_stale_lock_is_broken_and_others_kept(self):
        d = git_project()
        lock = common.Lock(d, stale=0.2)
        lock.path.write_text("someone-else", encoding="utf-8")
        old = time.time() - 5
        os.utime(lock.path, (old, old))
        with lock:
            self.assertEqual(lock.path.read_text(encoding="utf-8"), lock.token)
        self.assertFalse(lock.path.exists())
        other = common.Lock(d)
        other.path.write_text("not mine", encoding="utf-8")
        other.__exit__(None, None, None)
        self.assertTrue(other.path.exists())

    def test_other_tools_ignored(self):
        d = git_project()
        self.assertEqual(recorder.record("PostToolUse", {"tool_name": "Edit"}, d), (None, None))


class JudgeTest(unittest.TestCase):
    runs = {"X-01": {"status": "pass"}, "X-11": {"status": "fail", "exit_code": 1}, "X-12": {"status": "interrupt"}}

    def note(self, text):
        return binder.judge({"fields": {"검사한 것": text}}, self.runs)

    def test_backed_forms(self):
        for t in ["X-01 통과", "X-01은 통과", "`X-01` 통과", "X-01 (모든 시험 통과)", "X-01", "X-01 실행 통과",
                  "X-01로 통과 확인", "X-01, 실패 없이 통과", "X-01 실패 0건", "X-01: PASS", "X-01 → 통과", "실행X-01 통과"]:
            self.assertIsNone(self.note(t), t)

    def test_failed_run_cited_as_pass(self):
        for t in ["X-11 통과", "X-11은 통과", "X-11로 통과 확인", "X-11 실행 통과", "X-11, 통과", "X-11 **통과**",
                  "X-11 Pass", "X-11 성공", "X-11", "X-12 통과"]:
            self.assertIn("불일치", self.note(t) or "", t)

    def test_failed_run_cited_as_fail_is_fine(self):
        self.assertIsNone(self.note("X-11 실패 (재현 확인)"))

    def test_passed_run_cited_as_fail(self):
        self.assertIn("불일치", self.note("X-01 실패"))

    def test_unbacked(self):
        self.assertIn("Unbacked", self.note("시험을 돌려 통과함"))
        self.assertIn("Unbacked", self.note("X-99 통과"))

    def test_two_runs_each_with_its_own_verdict(self):
        self.assertIsNone(self.note("X-11 실패를 재현했고 고친 뒤 X-01 통과"))


class AuditTest(unittest.TestCase):
    def test_cancelled_needs_the_message_at_the_start(self):
        self.assertTrue(cli.cancelled({"is_error": True, "text": "The user doesn't want to proceed with this tool use."}))
        self.assertFalse(cli.cancelled({"is_error": True, "text": "Exit code 1\n! [rejected] main -> main\nwas rejected"}))
        self.assertFalse(cli.cancelled({"is_error": True, "text": "error: push was rejected"}))

    def test_expected_status(self):
        self.assertEqual(cli.expected_status({"is_error": False, "text": "ok"}), "pass")
        self.assertEqual(cli.expected_status({"is_error": True, "text": "Exit code 2\nx"}), "fail")


class HookTest(unittest.TestCase):
    def run_hook(self, d, stdin):
        return subprocess.run([sys.executable, str(REPO / "tracemark" / "hook.py"), "post"], cwd=d,
                              input=stdin, capture_output=True, text=True)

    def test_hook_never_fails_the_agent(self):
        d = git_project()
        for bad in ("{not json", "[1, 2]", '"text"'):
            self.assertEqual(self.run_hook(d, bad).returncode, 0, bad)
        r = self.run_hook(d, json.dumps({"cwd": str(d), "tool_name": "Bash", "tool_input": {"command": "ls"},
                                         "tool_use_id": "h1", "tool_response": {"stdout": ""}}))
        self.assertEqual(r.returncode, 0)
        self.assertIn("X-01", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
