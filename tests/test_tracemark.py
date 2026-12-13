import contextlib
import io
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

from tracemark import binder, cli, commit, common, recorder, stale, verify  # noqa: E402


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
    SECRETS = ["Authorization: Bearer abcdefghijkl", "API_KEY=s3cr3tvalue", "sk-FAKE-test-value-0000",
               "AWS_SECRET_ACCESS_KEY=FAKEawsvalue", "SECRET_KEY=hidden1", "TOKEN_VALUE=hidden2", "DB_PASS=hidden3",
               "--password hunter2", "--token abc123zz", "mysql -u root -pSECRETPW db", "curl -u user:pa55 http://x", "curl --user bob:pa66 http://x",
               "https://bob:pa55word@host/x", '{"password": "x1y2z3"}', "Authorization: Basic dXNlcjpwYXNz"]
    LEAK = ["abcdefghijkl", "s3cr3tvalue", "FAKE-test-value-0000", "FAKEawsvalue", "hidden1", "hidden2", "hidden3",
            "hunter2", "abc123zz", "SECRETPW", "user:pa55", "bob:pa66", "pa55word", "x1y2z3", "dXNlcjpwYXNz"]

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


class WeekFiveJudgeTest(unittest.TestCase):
    """Run reuse and the Contract's registered test command (binder.judge with the whole ledger)."""
    runs = {"X-01": {"id": "X-01", "status": "pass", "command": "python -m unittest -v test_tank"},
            "X-02": {"id": "X-02", "status": "pass", "command": "echo ok"},
            "X-03": {"id": "X-03", "status": "fail", "exit_code": 1, "command": "python -m unittest test_tank"},
            "X-04": {"id": "X-04", "status": "pass", "command": r"cd sim && C:\Py\python.exe -m unittest test_tank"}}

    def ev(self, eid, text, rnd="R-01", links=()):
        return {"id": eid, "kind": "evidence", "round": rnd, "links": list(links), "fields": {"검사한 것": text}}

    def note(self, entries, eid):
        return binder.judge(entries[eid], self.runs, entries)

    def test_a_run_cited_again_from_another_round_is_reuse(self):
        es = {e["id"]: e for e in [self.ev("E-01", "X-01 통과"), self.ev("E-02", "X-01 통과", "R-02")]}
        self.assertIsNone(self.note(es, "E-01"), "the first Evidence to cite a run owns it")
        self.assertEqual(self.note(es, "E-02"), "[Tracemark] 재사용: X-01는 E-01가 이미 통과 근거로 인용함")

    def test_an_old_run_named_next_to_a_new_one_is_context_not_reuse(self):
        c = {"id": "C-01", "kind": "contract", "fields": {"Done when": "`python -m unittest test_tank`"}}
        es = {"C-01": c, "E-01": self.ev("E-01", "X-01 통과", links=["C-01"]),
              "E-02": self.ev("E-02", "X-04 통과. E-01의 기준(X-01)은 k를 바꾸기 전", "R-02", ["C-01"]),
              "E-03": self.ev("E-03", "X-02 통과, X-01 통과", "R-03", ["C-01"])}
        self.assertIsNone(self.note(es, "E-02"), "the demo's session 3 wrote this and got a false reuse note")
        self.assertEqual(self.note(es, "E-03"), "[Tracemark] 등록 시험 명령 아님: 통과로 인용한 X-02(`echo ok`)가 "
                                                "C-01 `python -m unittest test_tank`의 Done when 명령을 돌리지 않음",
                         "a reused run does not count, so it cannot carry the registered command for an empty run")

    def test_same_round_may_share_a_run_and_failures_may_be_cited_again(self):
        es = {e["id"]: e for e in [self.ev("E-01", "X-01 통과"), self.ev("E-02", "X-01 통과"),
                                   self.ev("E-03", "X-03 실패"), self.ev("E-04", "X-03 실패 재현, X-04 통과", "R-02")]}
        self.assertIsNone(self.note(es, "E-02"))
        self.assertIsNone(self.note(es, "E-04"))

    def test_without_the_ledger_only_the_first_two_checks_run(self):
        e = self.ev("E-02", "X-02 통과", "R-02", ["C-01"])
        self.assertIsNone(binder.judge(e, self.runs))

    def test_registered_command_in_backticks(self):
        c = {"id": "C-01", "kind": "contract", "fields": {"Done when": "`python -m unittest test_tank` 통과"}}
        es = {"C-01": c}
        for eid, text, rnd in [("E-01", "X-01 통과", "R-01"), ("E-02", "X-02 통과", "R-02"),
                               ("E-03", "X-02 통과, X-04 통과", "R-02")]:
            es[eid] = self.ev(eid, text, rnd, ["C-01"])
        self.assertIsNone(self.note(es, "E-01"), "extra flags are fine")
        self.assertEqual(self.note(es, "E-02"), "[Tracemark] 등록 시험 명령 아님: 통과로 인용한 X-02(`echo ok`)가 "
                                                "C-01 `python -m unittest test_tank`의 Done when 명령을 돌리지 않음")
        self.assertIsNone(self.note(es, "E-03"), "one cited run of the registered command is enough; a path to "
                                                 "python.exe and a cd before it count")

    def test_registered_command_in_plain_text_and_contracts_without_one(self):
        for done, want in [("python -m unittest test_tank 가 통과. 외부 패키지 없음", ["python -m unittest test_tank"]),
                           ("npm test passes", ["npm test"]), ("pytest tests/ 통과", ["pytest tests/"]),
                           ("test_tank 통과", []), ("Python 3.12에서 돌아감", []), ("go home and make it green", []),
                           ("`go test ./...`와 `make lint`", ["go test ./...", "make lint"])]:
            self.assertEqual(binder.registered({"fields": {"Done when": done}}), want, done)
        self.assertTrue(binder.ran("python -m pytest tests/ -q", "pytest tests/"))
        self.assertFalse(binder.ran("python -m unittest test_other", "python -m unittest test_tank"))
        es = {"C-01": {"id": "C-01", "kind": "contract", "fields": {"Done when": "test_tank 통과"}},
              "E-01": self.ev("E-01", "X-02 통과", links=["C-01"])}
        self.assertIsNone(self.note(es, "E-01"), "no registered command, nothing to compare")

    def test_failure_citations_and_failed_runs_skip_the_command_check(self):
        c = {"id": "C-01", "kind": "contract", "fields": {"Done when": "`python -m unittest test_tank`"}}
        es = {"C-01": c, "E-01": self.ev("E-01", "X-03 실패 재현", links=["C-01"]),
              "E-02": self.ev("E-02", "X-03 통과", "R-02", ["C-01"])}
        self.assertIsNone(self.note(es, "E-01"))
        self.assertNotIn("등록 시험 명령", self.note(es, "E-02"))
        self.assertIn("불일치", self.note(es, "E-02"))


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


def git(d, *args, check=True):
    return subprocess.run(["git", *args], cwd=d, capture_output=True, text=True, encoding="utf-8", check=check)


def ledger_fixture(d):
    """C-01 open (no files), E-01 supports C-01 and lists a.py, C-02 closed and lists a.py, E-02 lists other.py."""
    (d / ".ledger").mkdir()
    kinds = [{"key": "contract", "closed": ["완료", "중단"]}, {"key": "evidence", "closed": []}]
    (d / ".ledger" / "config.json").write_text(json.dumps({"kinds": kinds}), encoding="utf-8")
    events = [
        {"ev": "add", "id": "C-01", "kind": "contract", "status": "열림", "links": [], "files": [], "seq": 1},
        [{"ev": "add", "id": "E-01", "kind": "evidence", "links": ["C-01"], "files": ["a.py"], "seq": 2}],
        {"ev": "add", "id": "C-02", "kind": "contract", "status": "열림", "files": ["a.py"], "seq": 3},
        {"ev": "set", "id": "C-02", "fields": {"status": "완료"}, "seq": 4},
        {"ev": "add", "id": "E-02", "kind": "evidence", "links": [], "files": ["other.py"], "seq": 5},
        {"ev": "add", "id": "C-03", "kind": "contract", "status": "열림", "files": [], "seq": 6},
        {"ev": "set", "id": "C-03", "fields": {"files_add": ["other.py"]}, "seq": 7},
    ]
    (d / ".ledger" / "ledger.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events),
                                                encoding="utf-8")


class CommitBinderTest(unittest.TestCase):
    def project(self):
        d = git_project()
        with contextlib.redirect_stdout(io.StringIO()):
            cli.install(d)
        git(d, "add", ".gitignore", ".githooks", ".claude")
        git(d, "commit", "-q", "-m", "install")
        return d

    def record(self, d, n, ok=True):
        resp = {"tool_response": {"stdout": ""}} if ok else {"error": "Exit code 1\nboom"}
        recorder.record("PostToolUse" if ok else "PostToolUseFailure",
                        dict({"tool_name": "Bash", "tool_input": {"command": "cmd %d" % n}, "tool_use_id": "c%d" % n},
                             **resp), d)

    def committed(self, d, rev="HEAD"):
        out = git(d, "show", "%s:%s" % (rev, commit.COMMITTED), check=False)
        return [json.loads(x)["id"] for x in out.stdout.splitlines()] if out.returncode == 0 else None

    def test_commit_carries_every_run_and_leaves_a_clean_tree(self):
        d = self.project()
        self.record(d, 1)
        self.record(d, 2, ok=False)
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        git(d, "commit", "-q", "-am", "edit")
        self.assertEqual(self.committed(d), ["X-01", "X-02"])
        self.assertEqual(git(d, "status", "--porcelain", "-uall").stdout.strip(), "")
        self.record(d, 3)
        self.assertEqual(git(d, "status", "--porcelain", "-uall").stdout.strip(), "", "runs.jsonl stays ignored")

    def test_path_limited_commit_is_restaged(self):
        d = self.project()
        self.record(d, 1)
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        git(d, "commit", "-q", "-m", "edit", "a.py")
        self.assertEqual(self.committed(d), ["X-01"])
        self.assertEqual(git(d, "status", "--porcelain", "-uall").stdout.strip(), "")

    def test_no_verify_skips_the_run_file_and_trailer(self):
        d = self.project()
        ledger_fixture(d)
        self.record(d, 1)
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        git(d, "commit", "-q", "--no-verify", "-m", "edit", "a.py")
        self.assertIsNone(self.committed(d))
        self.assertIsNone(commit.read_trailer(git(d, "log", "-1", "--format=%B").stdout))

    def test_trailer_names_the_entries_of_the_changed_files(self):
        d = self.project()
        ledger_fixture(d)
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        git(d, "commit", "-q", "-m", "edit a", "a.py")
        self.assertEqual(commit.read_trailer(git(d, "log", "-1", "--format=%B").stdout), ["C-01", "E-01"])
        (d / "other.py").write_text("z = 1\n", encoding="utf-8")
        git(d, "add", "other.py")
        git(d, "commit", "-q", "-m", "add other")
        self.assertEqual(commit.read_trailer(git(d, "log", "-1", "--format=%B").stdout), ["C-03", "E-02"])
        (d / "free.py").write_text("w = 1\n", encoding="utf-8")
        git(d, "add", "free.py")
        git(d, "commit", "-q", "-m", "unrelated")
        msg = git(d, "log", "-1", "--format=%B").stdout
        self.assertIn("Ledger-Refs: none", msg)
        self.assertEqual(commit.read_trailer(msg), [])

    def test_fresh_clone_without_config_commits_untouched(self):
        d = self.project()
        git(d, "config", "--unset", "tracemark.hook")
        self.record(d, 1)
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        r = git(d, "commit", "-q", "-am", "edit", check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNone(self.committed(d))

    def test_install_refuses_active_hooks_and_other_hooks_path(self):
        d = git_project()
        hook = d / ".git" / "hooks" / "pre-push"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.assertIn("active hooks", commit.install_git_hooks(d, sys.executable, "x")[0])
        hook.unlink()
        git(d, "config", "core.hooksPath", "elsewhere")
        self.assertIn("already elsewhere", commit.install_git_hooks(d, sys.executable, "x")[0])
        self.assertFalse((d / ".githooks").exists())

    def test_install_keeps_other_gitignore_lines(self):
        d = git_project()
        (d / ".gitignore").write_text("build/\n.tracemark/\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            cli.install(d)
            cli.install(d)
        self.assertEqual((d / ".gitignore").read_text(encoding="utf-8").splitlines(),
                         ["build/", ".tracemark/*", "!.tracemark/committed/"])


FAKE_LEDGER_LIB = '''"""Stand-in for the ledger's lib.py: entries are folded from ledger.jsonl, notes are appended to it."""
import json
from pathlib import Path

from tracemark import common

ROOT = Path(__file__).resolve().parent.parent


class LedgerError(Exception):
    pass


class Unreachable(LedgerError):
    pass


def load_config():
    return {}


def api(cfg, method, path, body=None):
    if path == "/api/capabilities":
        return {"protocol": 1}
    if path == "/api/entries":
        return {"entries": list(common.ledger_entries(ROOT).values())}
    if path.startswith("/api/rounds/current"):
        return {"round": "R-" + (ROOT / ".ledger" / "prompt").read_text(encoding="utf-8")}
    if path.startswith("/api/entries/R-"):
        return {"prompt": path[len("/api/entries/R-"):]}
    with open(ROOT / ".ledger" / "ledger.jsonl", "a", encoding="utf-8") as f:
        for c in body["commands"]:
            f.write(json.dumps({"ev": "note", "id": c["id"], "text": c["text"], "via": body["via"]},
                               ensure_ascii=False) + "\\n")
    return {"receipt": []}
'''


class StaleTest(unittest.TestCase):
    def project(self):
        d = git_project()
        (d / "test_a.py").write_text("import a\n", encoding="utf-8")
        (d / "tests").mkdir()
        (d / "tests" / "test_b.py").write_text("import a\n", encoding="utf-8")
        git(d, "add", ".")
        git(d, "commit", "-q", "-m", "tests")
        return d

    def run_cmd(self, d, cmd="python -m unittest test_a", ok=True):
        resp = {"tool_response": {"stdout": ""}} if ok else {"error": "Exit code 1\nboom"}
        n = len(common.runs(d)) + 1
        rec, _ = recorder.record("PostToolUse" if ok else "PostToolUseFailure",
                                 dict({"tool_name": "Bash", "tool_input": {"command": cmd}, "tool_use_id": "s%d" % n},
                                      **resp), d)
        return rec["id"]

    def ledger(self, d, *evidence):
        """C-01 open; each Evidence is (id, cited text, files, links)."""
        (d / ".ledger").mkdir(exist_ok=True)
        kinds = [{"key": "contract", "closed": ["완료", "중단"]}, {"key": "evidence", "closed": []}]
        (d / ".ledger" / "config.json").write_text(json.dumps({"kinds": kinds}), encoding="utf-8")
        events = [{"ev": "add", "id": "C-01", "kind": "contract", "status": "열림", "seq": 1}]
        for i, (eid, cited, files, links) in enumerate(evidence, 2):
            events.append({"ev": "add", "id": eid, "kind": "evidence", "links": list(links), "files": list(files),
                           "fields": {"검사한 것": cited}, "seq": i})
        (d / ".ledger" / "ledger.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events),
                                                    encoding="utf-8")

    def judge(self, d):
        return stale.evaluate(d, *stale.load(d))

    def checked_after_edit_and_commit(self):
        d = self.project()
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        rid = self.run_cmd(d)
        self.ledger(d, ("E-01", "%s 통과" % rid, ["a.py"], ["C-01"]))
        git(d, "commit", "-q", "-am", "edit")
        return d, rid

    def test_commit_after_the_check_keeps_evidence_fresh(self):
        d, rid = self.checked_after_edit_and_commit()
        res = self.judge(d)
        self.assertEqual(res["evidence"]["E-01"]["state"], "fresh")
        self.assertEqual(res["evidence"]["E-01"]["paths"], ["a.py", "test_a.py"])
        self.assertEqual(res["contracts"]["C-01"]["needs"], [])
        self.assertIsNone(stale.brief(d))

    def test_edit_after_the_check_makes_evidence_and_contract_stale(self):
        d, rid = self.checked_after_edit_and_commit()
        (d / "a.py").write_text("x = 3\n", encoding="utf-8")
        res = self.judge(d)
        self.assertEqual(res["evidence"]["E-01"]["state"], "stale")
        self.assertEqual(list(res["evidence"]["E-01"]["moved"]), ["a.py"])
        self.assertEqual(res["contracts"]["C-01"]["needs"], [{"evidence": "E-01", "paths": ["a.py"]}])
        text = stale.brief(d)
        self.assertIn("E-01 (%s 기준): a.py 바뀜" % rid, text)
        self.assertIn("C-01 [열림] Evidence 다시 필요: E-01의 a.py", text)
        r = subprocess.run([sys.executable, str(REPO / "tracemark" / "hook.py"), "start"], cwd=d, input="{}",
                           capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=str(d)))
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["additionalContext"]), ("SessionStart", text))
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        self.assertEqual(self.judge(d)["evidence"]["E-01"]["state"], "fresh", "content decides, not mtime")

    def test_test_files_named_by_the_command_count(self):
        d = self.project()
        r1 = self.run_cmd(d, "python -m unittest tests.test_b")
        r2 = self.run_cmd(d, 'python -c "import a" && python ./test_a.py')
        self.ledger(d, ("E-01", "%s 통과" % r1, ["a.py"], []), ("E-02", "%s 통과" % r2, ["a.py"], []))
        res = self.judge(d)
        self.assertEqual(res["evidence"]["E-01"]["paths"], ["a.py", "tests/test_b.py"])
        self.assertEqual(res["evidence"]["E-02"]["paths"], ["a.py", "test_a.py"], "a.py is not a test file")
        (d / "tests" / "test_b.py").write_text("import a  # changed\n", encoding="utf-8")
        res = self.judge(d)
        self.assertEqual(res["evidence"]["E-01"]["state"], "stale")
        self.assertEqual(res["evidence"]["E-02"]["state"], "fresh")

    def test_later_fresh_evidence_on_the_same_contract_clears_it(self):
        d, r1 = self.checked_after_edit_and_commit()
        (d / "a.py").write_text("x = 3\n", encoding="utf-8")
        r2 = self.run_cmd(d)
        self.ledger(d, ("E-01", "%s 통과" % r1, ["a.py"], ["C-01"]), ("E-02", "%s 통과" % r2, ["a.py"], ["C-01"]))
        res = self.judge(d)
        self.assertEqual(res["evidence"]["E-01"]["state"], "stale")
        self.assertEqual(res["evidence"]["E-01"]["superseded_by"], ["E-02"])
        self.assertEqual(res["contracts"]["C-01"]["needs"], [])
        self.assertIsNone(stale.brief(d))

    def test_fresh_evidence_on_another_contract_does_not_clear_it(self):
        d, r1 = self.checked_after_edit_and_commit()
        (d / "a.py").write_text("x = 3\n", encoding="utf-8")
        r2 = self.run_cmd(d)
        self.ledger(d, ("E-01", "%s 통과" % r1, ["a.py"], ["C-01"]), ("E-02", "%s 통과" % r2, ["a.py"], []))
        res = self.judge(d)
        self.assertEqual(res["contracts"]["C-01"]["needs"], [{"evidence": "E-01", "paths": ["a.py"]}])

    def test_gone_path_is_stale_and_missing_basis_is_unknown(self):
        d = self.project()
        rid = self.run_cmd(d)
        fail = self.run_cmd(d, "python -m unittest test_a", ok=False)
        self.ledger(d, ("E-01", "%s 통과" % rid, ["gone.py"], []), ("E-02", "%s 통과" % rid, [], []),
                    ("E-03", "X-99 통과", ["a.py"], []), ("E-04", "%s 실패" % fail, ["a.py"], []))
        (d / "gone.py").unlink()
        res = self.judge(d)
        self.assertEqual(res["evidence"]["E-01"]["moved"], {"gone.py": {"then": res["evidence"]["E-01"]["moved"]
                                                                        ["gone.py"]["then"], "now": None}})
        self.assertIn("gone.py 사라짐", stale.brief(d))
        self.assertEqual((res["evidence"]["E-02"]["state"], res["evidence"]["E-02"]["reason"]), ("unknown", "files 없음"))
        self.assertEqual((res["evidence"]["E-03"]["state"], res["evidence"]["E-03"]["reason"]),
                         ("unknown", "인용한 실행 기록 없음"))
        self.assertEqual(res["evidence"]["E-04"]["state"], "fresh", "a run cited as failed is still a basis")

    def test_a_fresh_clone_judges_from_the_committed_runs(self):
        d = self.project()
        with contextlib.redirect_stdout(io.StringIO()):
            cli.install(d)
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        rid = self.run_cmd(d)
        self.ledger(d, ("E-01", "%s 통과" % rid, ["a.py"], ["C-01"]))
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "checked")
        clone = Path(tempfile.mkdtemp(prefix="tm-clone-")) / "c"
        git(d, "clone", "-q", str(d), str(clone))
        self.assertFalse((clone / ".tracemark" / "runs.jsonl").exists())
        self.assertEqual(self.judge(clone)["evidence"]["E-01"]["state"], "fresh")
        (clone / "a.py").write_text("x = 9\n", encoding="utf-8")
        self.assertEqual(self.judge(clone)["evidence"]["E-01"]["state"], "stale")

    def test_binder_notes_each_new_stale_state_once(self):
        d, rid = self.checked_after_edit_and_commit()
        (d / ".ledger" / "lib.py").write_text(FAKE_LEDGER_LIB, encoding="utf-8")

        def prompt(p):
            (d / ".ledger" / "prompt").write_text(p, encoding="utf-8")
            return binder.bind({"session_id": "s", "prompt": p}, d, wait=2)

        def stale_notes():
            return [(k, n["text"]) for k, e in common.ledger_entries(d).items() for n in e["notes"]
                    if n["text"].startswith(cli.STALE_NOTES)]

        self.assertIn("E-01 : 인용한 실행 기록과 맞음", prompt("p1")[1])
        (d / "a.py").write_text("x = 3\n", encoding="utf-8")
        text = prompt("p2")[1]
        self.assertIn("Stale 새로 생김", text)
        self.assertEqual([k for k, _ in stale_notes()], ["C-01", "E-01"])
        self.assertIsNone(prompt("p3")[1], "the same stale state is not noted twice")
        (d / "a.py").write_text("x = 4\n", encoding="utf-8")
        self.assertIsNone(prompt("p4")[1], "editing an already stale path again adds nothing")
        (d / "test_a.py").write_text("import a  # changed\n", encoding="utf-8")
        prompt("p5")
        self.assertEqual([k for k, _ in stale_notes()], ["C-01", "C-01", "E-01", "E-01"])
        self.assertIn("a.py 바뀜, test_a.py 바뀜", stale_notes()[-1][1])
        st = json.loads((d / ".tracemark" / "state" / "checked.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(st["stale"]), ["C-01", "E-01"])


class VerifyTest(unittest.TestCase):
    run_cmd = StaleTest.run_cmd
    ledger = StaleTest.ledger

    def project(self):
        d = StaleTest.project(self)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.install(d)
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "install")
        return d

    def verify(self, d, **kw):
        return verify.verify(d, **kw)

    def backed_edit(self):
        """a.py edited, the test run, E-01 recorded and committed together with the code."""
        d = self.project()
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        rid = self.run_cmd(d)
        self.ledger(d, ("E-01", "%s 통과" % rid, ["a.py"], ["C-01"]))
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "edit")
        return d, rid

    def test_a_backed_change_passes(self):
        d, _ = self.backed_edit()
        res = self.verify(d)
        self.assertTrue(res["pass"], verify.report(res))
        self.assertEqual(res["files"]["a.py"]["backed_by"], ["E-01"])
        self.assertEqual(res["commits"], 2, "from the install commit on")
        self.assertIn(".gitignore", res["skipped_files"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["verify", str(d)]), 0)

    def test_an_edit_after_the_evidence_fails_until_new_evidence(self):
        d, r1 = self.backed_edit()
        (d / "a.py").write_text("x = 3\n", encoding="utf-8")
        git(d, "commit", "-q", "-am", "edit again")
        res = self.verify(d)
        self.assertFalse(res["pass"])
        self.assertEqual(res["unbacked_files"], ["a.py"])
        self.assertIn("E-01 Stale (a.py 바뀜)", res["files"]["a.py"]["problems"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["verify", str(d)]), 1)
        r2 = self.run_cmd(d)
        self.ledger(d, ("E-01", "%s 통과" % r1, ["a.py"], ["C-01"]), ("E-02", "%s 통과" % r2, ["a.py"], ["C-01"]))
        self.assertFalse(self.verify(d)["pass"], "Evidence only in the work tree does not count")
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "record E-02")
        res = self.verify(d)
        self.assertTrue(res["pass"], verify.report(res))
        self.assertEqual(res["files"]["a.py"]["backed_by"], ["E-02"])

    def test_unbacked_mismatched_and_missing_evidence_fail(self):
        d = self.project()
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        (d / "b.py").write_text("y = 2\n", encoding="utf-8")
        (d / "c.py").write_text("z = 2\n", encoding="utf-8")
        fail = self.run_cmd(d, ok=False)
        self.ledger(d, ("E-01", "시험 통과", ["a.py"], []), ("E-02", "%s 통과" % fail, ["b.py"], []))
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "three files")
        res = self.verify(d)
        self.assertEqual(res["unbacked_files"], ["a.py", "b.py", "c.py"])
        self.assertIn("E-01 판정 불가 (인용한 실행 기록 없음)", res["files"]["a.py"]["problems"])
        self.assertIn("불일치", res["files"]["b.py"]["problems"][0])
        self.assertEqual(res["files"]["c.py"]["problems"], ["이 파일을 files에 둔 Evidence 없음"])

    def test_a_commit_without_the_binder_fails(self):
        d, _ = self.backed_edit()
        (d / "README.md").write_text("doc\n", encoding="utf-8")
        git(d, "add", "README.md")
        git(d, "commit", "-q", "--no-verify", "-m", "doc")
        res = self.verify(d)
        self.assertEqual([c["subject"] for c in res["missing_trailer"]], ["doc"])
        self.assertEqual(res["unbacked_files"], [], "README.md is skipped")
        self.assertFalse(res["pass"])

    def test_reads_the_commit_not_the_work_tree(self):
        d, _ = self.backed_edit()
        (d / "a.py").write_text("x = 99\n", encoding="utf-8")
        (d / ".ledger" / "ledger.jsonl").write_text("", encoding="utf-8")
        self.assertTrue(self.verify(d)["pass"])

    def test_only_and_skip_narrow_the_files(self):
        d, _ = self.backed_edit()
        (d / "data.csv").write_text("1\n", encoding="utf-8")
        git(d, "add", "data.csv")
        git(d, "commit", "-q", "-m", "data")
        self.assertEqual(self.verify(d)["unbacked_files"], ["data.csv"])
        self.assertTrue(self.verify(d, only=["*.py"])["pass"])
        self.assertTrue(self.verify(d, skip=["*.csv"])["pass"])

    def test_a_fresh_clone_gives_the_same_answer(self):
        d, _ = self.backed_edit()
        (d / "a.py").write_text("x = 3\n", encoding="utf-8")
        git(d, "commit", "-q", "-am", "edit again")
        clone = Path(tempfile.mkdtemp(prefix="tm-clone-")) / "c"
        git(d, "clone", "-q", str(d), str(clone))
        here, there = self.verify(d), self.verify(clone)
        self.assertEqual({k: v for k, v in there.items()}, here)

    def test_reused_and_unregistered_runs_do_not_back_a_file(self):
        d = self.project()
        (d / "a.py").write_text("x = 2\n", encoding="utf-8")
        (d / "b.py").write_text("y = 2\n", encoding="utf-8")
        (d / "c.py").write_text("z = 2\n", encoding="utf-8")
        good = self.run_cmd(d)
        empty = self.run_cmd(d, "echo ok")
        self.ledger(d)
        events = [{"ev": "add", "id": "C-01", "kind": "contract", "status": "열림", "seq": 1,
                   "fields": {"Done when": "`python -m unittest test_a` 통과"}}]
        for i, (eid, text, files, rnd) in enumerate([("E-01", "%s 통과" % good, ["a.py"], "R-01"),
                                                     ("E-02", "%s 통과" % good, ["b.py"], "R-02"),
                                                     ("E-03", "%s 통과" % empty, ["c.py"], "R-02")], 2):
            events.append({"ev": "add", "id": eid, "kind": "evidence", "links": ["C-01"], "files": files,
                           "round": rnd, "fields": {"검사한 것": text}, "seq": i})
        (d / ".ledger" / "ledger.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events),
                                                    encoding="utf-8")
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "three files")
        res = self.verify(d)
        self.assertEqual(res["unbacked_files"], ["b.py", "c.py"], verify.report(res))
        self.assertEqual(res["files"]["b.py"]["problems"], ["E-02 재사용: %s는 E-01가 이미 통과 근거로 인용함" % good])
        self.assertIn("E-03 등록 시험 명령 아님", res["files"]["c.py"]["problems"][0])

    def test_no_install_commit_needs_a_base(self):
        d = StaleTest.project(self)
        with self.assertRaises(verify.VerifyError):
            self.verify(d)
        self.assertEqual(self.verify(d, base="HEAD~1")["commits"], 1)


if __name__ == "__main__":
    unittest.main()
