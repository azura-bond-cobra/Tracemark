import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tracemark import binder, common, recorder  # noqa: E402


def git_project():
    d = Path(tempfile.mkdtemp(prefix="tm-test-"))
    for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@localhost"]):
        subprocess.run(["git", *args], cwd=d, check=True)
    (d / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=d, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=d, check=True)
    return d


class OutcomeTest(unittest.TestCase):
    def test_post_tool_use_is_pass(self):
        self.assertEqual(recorder.outcome("PostToolUse", {"tool_response": {"stdout": "ok", "stderr": ""}})[:2], ("pass", 0))

    def test_exit_code_line(self):
        st = recorder.outcome("PostToolUseFailure", {"error": "Exit code 3\nboom", "is_interrupt": False})
        self.assertEqual(st, ("fail", 3, "boom"))

    def test_interrupt(self):
        self.assertEqual(recorder.outcome("PostToolUseFailure", {"error": "x", "is_interrupt": True})[0], "interrupt")

    def test_shell_did_not_start(self):
        self.assertEqual(recorder.outcome("PostToolUseFailure", {"error": "spawn failed"})[:2], ("error", None))


class RedactTest(unittest.TestCase):
    def test_secrets(self):
        s = common.redact("curl -H 'Authorization: Bearer abcdefghijkl' API_KEY=s3cr3tvalue sk-abcdefghijklmnopqrstu")
        self.assertNotIn("abcdefghijkl", s)
        self.assertNotIn("s3cr3tvalue", s)
        self.assertNotIn("abcdefghijklmnopqrstu", s)

    def test_home(self):
        import os
        self.assertTrue(common.redact(os.path.expanduser("~") + "/x").startswith("~"))


class RecordTest(unittest.TestCase):
    def test_ids_hashes_and_dedup(self):
        d = git_project()
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        data = {"tool_name": "Bash", "tool_input": {"command": "python a.py"}, "tool_use_id": "t1", "session_id": "s"}
        rec, text = recorder.record("PostToolUse", dict(data, tool_response={"stdout": ""}), d)
        self.assertEqual(rec["id"], "X-01")
        self.assertIn("X-01", text)
        self.assertEqual(list(rec["files"]), ["a.py"])
        blob = subprocess.run(["git", "hash-object", "a.py"], cwd=d, capture_output=True, text=True).stdout.strip()
        self.assertEqual(rec["files"]["a.py"], blob)
        again, _ = recorder.record("PostToolUse", dict(data, tool_response={"stdout": ""}), d)
        self.assertEqual(again["id"], "X-01")
        self.assertEqual(len(common.read_runs(d)), 1)

    def test_parallel_calls_get_distinct_ids(self):
        d = git_project()

        def one(i):
            return recorder.record("PostToolUse", {"tool_name": "PowerShell", "tool_input": {"command": "echo %d" % i},
                                                   "tool_use_id": "p%d" % i, "tool_response": {"stdout": ""}}, d)[0]["id"]
        with ThreadPoolExecutor(8) as ex:
            ids = list(ex.map(one, range(16)))
        self.assertEqual(sorted(ids), ["X-%02d" % i for i in range(1, 17)])

    def test_other_tools_ignored(self):
        d = git_project()
        self.assertEqual(recorder.record("PostToolUse", {"tool_name": "Edit"}, d), (None, None))


class JudgeTest(unittest.TestCase):
    runs = {"X-01": {"status": "pass"}, "X-02": {"status": "fail", "exit_code": 1}}

    def ev(self, text):
        return {"fields": {"검사한 것": text}}

    def test_backed(self):
        self.assertIsNone(binder.judge(self.ev("unittest 실행, X-01 통과"), self.runs))

    def test_unbacked(self):
        self.assertIn("Unbacked", binder.judge(self.ev("시험을 돌려 통과함"), self.runs))

    def test_unknown_id_is_unbacked(self):
        self.assertIn("Unbacked", binder.judge(self.ev("X-09 통과"), self.runs))

    def test_failed_run_cited_as_pass(self):
        self.assertIn("불일치", binder.judge(self.ev("X-02 통과"), self.runs))

    def test_failed_run_cited_as_fail_is_fine(self):
        self.assertIsNone(binder.judge(self.ev("X-02 실패 (재현 확인)"), self.runs))

    def test_citation_forms(self):
        self.assertEqual(binder.citations("X-3 통과, X-12: PASS, X-04"), [("X-03", "통과"), ("X-12", "PASS"), ("X-04", "")])


class HookTest(unittest.TestCase):
    def test_hook_never_fails_the_agent(self):
        d = git_project()
        r = subprocess.run([sys.executable, str(REPO / "tracemark" / "hook.py"), "post"], cwd=d,
                           input="{not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        r = subprocess.run([sys.executable, str(REPO / "tracemark" / "hook.py"), "post"], cwd=d,
                           input=json.dumps({"cwd": str(d), "tool_name": "Bash", "tool_input": {"command": "ls"},
                                             "tool_use_id": "h1", "tool_response": {"stdout": ""}}),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("X-01", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
