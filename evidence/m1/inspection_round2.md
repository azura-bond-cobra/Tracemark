# Tracemark 첫 마일스톤 Inspection 보고서 (2회차, 수정 확인)

- 대상 커밋: e35313ad1f5e881f7739138e20f841d425beacf4
- 비교 기준: a27cce9 (1회차 대상)
- 검토자: Fable 5.2 (claude-fable-5-2)
- 읽은 파일과 실행한 것:
  - 읽은 파일: `docs/inspection_brief.md`, `evidence/m1/inspection_round1.md`, `docs/milestone1.md`, `docs/run_record.md`, `README.md`, `AGENTS.md`, `docs/plan.md`(1주 차 줄만), `tracemark/`의 `binder.py`, `cli.py`, `common.py`, `recorder.py`, `hook.py` 전문, `replay/replay.py`, `scenario/run_sessions.py` 전문, `tests/test_tracemark.py`(시험 이름 전부와 132~185줄), `evidence/m1/unittest.txt`, `evidence/m1/replay/`의 `result.md`, `result.json`, `runs.jsonl`, `ledger.jsonl`(Tracemark 표식 사건만 집계), `evidence/m1/sessions/`의 `meta.json`, `sessions.json`, `audit_runs.json`, `check_ledger.json`, `runs.jsonl`, `ledger.jsonl`(사건 19건 전부), `session1~4.json`(`permission_denials`, `subagent_stats`, `terminal_reason`만), `vendor/simple_ledger.zip` 안의 `.ledger/lib.py` 256~320줄(지문)과 `LedgerError`/`Unreachable` 정의, `.ledger/server.py`의 `LIMITS`, submission, note 사건 부분
  - 실행한 것: `git rev-parse HEAD`, `git log --oneline a27cce9~2..e35313a`, `git diff --stat a27cce9 e35313a`, `git diff 987ffa6 e35313a -- scenario tracemark`, `git diff --stat e7d8a2b e35313a`, `python -m unittest discover tests`(25건 OK), 읽기 전용 `python -B -c`로 `binder.citations`/`binder.judge`(1회차 지적 4의 문장 전부와 추가 문장 36개), `common.redact`(1회차 지적 14의 꼴 전부), `recorder.outcome`, `cli.cancelled`/`cli.expected_status` 호출, 세션의 Evidence 2건을 세션의 `runs.jsonl`에 대어 `binder.judge` 재계산, 재생 `ledger.jsonl`의 Tracemark 사건 재집계

## 판정

1. 기준 1: **판정 가능**. `evidence/m1/sessions/audit_runs.json`이 대화 기록 4개, 셸 호출 6건(Bash 3, PowerShell 3, 실패 1), 누락 0, 상태 불일치 0, 조건 5개 모두 참이다. 6건의 `tool_use_id`와 상태가 `sessions/runs.jsonl`의 X-01~X-06과 맞는 것을 확인했다. 세션은 7e4d2cb에서 돌았고(`meta.json`), 그 뒤 e35313a까지 `audit_runs` 코드는 바뀌지 않았다(`git diff 987ffa6 e35313a`는 `check_ledger`와 `meta.json` 쓰기만 바꿈). 대화 기록 자체는 저장소에 없어 대조를 다시 돌리지는 못했다.
2. 기준 2: **판정 가능**. `evidence/m1/replay/result.md`, `result.json`: A 10건(서로 다른 인용 꼴 10가지) note 없음 10/10, B 10건 Unbacked 10/10. Hook 입력이 스크립트가 만든 것이라는 점은 1회차와 같다.
3. 기준 3: **판정 가능**. `evidence/m1/replay/result.md`: C 5건이 서로 다른 꼴 5가지(조사 붙음, 낱말 없음, 낱말 떨어짐, 강조 표시)이고 불일치 5/5다. 1회차의 조건(한 꼴에서만 참)은 없어졌다.
4. 기준 4: **판정 가능**. 재생(`replay/result.json`의 `check4`): zip 14개 일치, 더해진 파일 없음, kinds 같음, commit 1건(`author: adapter`, `via: tracemark`)과 note 15건(`via`/`client: tracemark`)이며 `replay/ledger.jsonl`에서 같은 수를 다시 세어 확인했다. 실제 세션(`sessions/check_ledger.json`): zip 14개 일치, Tracemark 사건 0건, Binder가 본 Evidence 2건 모두 note 불필요(두 건을 세션의 `runs.jsonl`에 대어 다시 계산해도 note 없음). 따라서 실제 세션에서는 adapter 길 사건이 한 건도 생기지 않았고, 사건 쪽의 실증은 재생에만 있다. `notes_match_binder`는 Binder가 한 번도 돌지 않아도 참이 되므로(`checked.json` 없음 → 빈 목록끼리 같음) `binder_checked` 값을 함께 보아야 한다.

## 1회차 지적의 처리

| # | 1회차 심각도 | 처리(해결 / 일부 해결 / 미해결) | 확인한 것 |
| --- | --- | --- | --- |
| 1 | 높음 | 해결 | `cli.py`의 `audit_runs`가 `a_failed_call`(`statuses["fail"] >= 1`)과 `bash_and_powershell`(각 1건 이상)을 `conditions`에 넣고 `pass`는 `all(conditions.values())`다. `audit_runs.json`에서 실패 1, Bash 3, PowerShell 3. |
| 2 | 높음 | 해결 | `run_sessions.py`가 `expect_transcripts=len(SESSIONS)`를 넘기고, `all_transcripts` 조건이 읽은 파일 수와 견준다. 빠진 대화 기록은 목록에서 빠지므로 수가 모자라 실패한다. `audit_runs.json`의 `transcripts` 4개. |
| 3 | 높음 | 일부 해결 | `evidence/m1/sessions/`(대조 결과, 세션 출력, `runs.jsonl`, `ledger.jsonl`, `meta.json`)가 들어왔다. `docs/milestone1.md`는 여전히 "결과는 이 문서의 3절과 `evidence/m1/`에 쌓는다"로 끝나고 3절이 없다. |
| 4 | 높음 | 해결 | `ID_RE`가 `(?<![A-Za-z0-9])X-(\d{1,4})(?!\d)`로 바뀌었고, 판정 낱말이 없으면 통과 주장으로 본다. 1회차 근거의 문장을 모두 넣어 봄: `X-11은 통과`, `X-11로 통과 확인`, `실행X-11 통과`, `X-11 실행 통과`, `X-11, 통과`, `X-11 → 통과`, `` `X-11` 통과 ``, `X-11 **통과**`, `X-11 (모든 시험 통과)`, `X-11 Pass`, `X-11 성공`, `X-11`은 모두 불일치 note, `X-01 실패 없이 통과`와 `X-01 실패 0건`은 note 없음. 중단, 백그라운드 실행을 인용해도 note. 남은 것(낮음): 통과한 실행에 `X-01 1 failed, 3 passed`처럼 쉼표 앞 절에 실패 낱말만 있으면 "실패로 인용" 불일치로 잡는다(틀린 통과 쪽은 아님). |
| 5 | 중간 | 해결 | `replay.py`의 `A_FORMS` 10가지, `C_FORMS` 5가지와 `tests/test_tracemark.py`의 `JudgeTest`(조사, 떨어진 낱말, 낱말 없음, `X-99`)를 확인. 없는 ID는 단위 시험에만 있고 재생에는 없다. |
| 6 | 높음 | 해결 | `binder.py`가 `MAX_COMMANDS = 20`씩 나눠 commit하고 묶음마다 submission을 따로 만들며, 보낸 Evidence만 `checked.json`에 적고 실패하면 남은 건수를 알린다. 서버 한도는 `LIMITS["commands"] = 20`. 21건 이상을 실제로 보내는 시험이나 재생은 없어 코드로만 확인했다. |
| 7 | 중간 | 해결 | `cli.install`이 `.gitignore`에 `.tracemark/` 전체를 넣는다. Ledger의 지문은 `git status`와 `ls-files --others --exclude-standard`라 무시된 파일은 들어가지 않는다(`lib.py:304-309`). 세션의 `ledger.jsonl`에서 셸 호출이 있던 R-02, R-03의 `record_state`가 `됨`이다. README의 '붙이기'와 '한계'에 적혀 있다. |
| 8 | 중간 | 해결 | `cancelled`가 글의 시작만 `CANCELLED`와 맞추고, 앞 3줄 안에 `Exit code N`이 있으면 취소로 보지 않는다. `Exit code 1\n ! [rejected] ... was rejected`와 `error: push was rejected`는 취소 아님, 거부 문구로 시작하는 글은 취소로 나옴을 실행해 확인. |
| 9 | 중간 | 해결 | `check_ledger`가 `[Tracemark]`로 시작하는 note를 표식과 무관하게 모으고, commit의 receipt note 수와 note 사건 수(`receipts_match_notes`), `checked.json`의 note 판정 목록과 note가 붙은 Evidence 목록(`notes_match_binder`)을 견준다. 재생 결과에서 15, 15, 같은 목록. |
| 10 | 낮음 | 해결 | `extra_ledger_files`(state, `__pycache__`, `ledger.jsonl`, `config.json` 제외)와 `kinds_unchanged`(`config.json`과 `config.default.json`의 kinds)가 조건에 있다. 두 evidence에서 빈 목록, true. |
| 11 | 중간 | 해결 | `checked.json`이 Evidence마다 '검사한 것'의 해시(`digest`)를 적고, 다르면 다시 대조한다(`binder.py`의 `todo`). 남은 것(낮음): 고쳐서 근거가 생긴 Evidence는 결과가 `ok`로 바뀌지만 옛 note는 원장에 남아 `notes_match_binder`가 거짓이 된다(거짓 실패 쪽). |
| 12 | 중간 | 해결 | 제안과 다른 방법이다: 보내기 전에 그 Evidence에 `via: tracemark`이고 글이 같은 note가 이미 있으면 보내지 않고 `note`로만 적는다(`already_noted`). 응답을 잃은 뒤의 다음 프롬프트에서 중복을 막는다. 코드로만 확인했다. |
| 13 | 중간 | 해결 | `call`이 `Unreachable`이면 8초까지 다시 시도하고, 끝내 못 닿으면 `hook.log`와 additionalContext에 남긴다. 라운드를 못 찾은 경우도 같다. |
| 14 | 중간 | 해결 | 1회차 근거의 꼴을 모두 넣어 봄: `AWS_SECRET_ACCESS_KEY=`, `SECRET_KEY=`, `TOKEN_VALUE=`, `DB_PASS=`, `--password x`, `--token x`, `mysql -pX`, `curl -u a:b`, `https://a:b@host`, `{"password": "x"}`, `Authorization: Basic ...` 모두 가려진다. `output_tail`은 없어지고 `output_lines`와 해시만 남는다. 남은 것(낮음): `curl --user a:b`는 그대로 남고, `echo passed: 3`이나 `Co-Authored-By: ...`처럼 비밀이 아닌 글도 가려진다. |
| 15 | 중간 | 해결 | `next_id`가 파일의 가장 큰 번호와 `state/counter` 중 큰 쪽 + 1을 준다. `test_ids_never_reused` 통과. |
| 16 | 중간 | 해결 | `blob_hashes`가 `--stdin-paths`로 넘기고, 수가 안 맞으면 경로별로 다시 해시해 실패한 경로를 `hash_failed`에 적는다. 하위 폴더일 때의 prefix도 뗀다. |
| 17 | 낮음 | 해결 | README와 `docs/run_record.md`가 "그 시점에 HEAD와 다른 파일", "지워진 파일은 null"로 적고, `changed_files`가 지운 경로를 `(path, True)`로 돌려 `None`이 된다. |
| 18 | 낮음 | 해결 | `common.git`이 `git --no-optional-locks`를 쓴다. |
| 19 | 낮음 | 일부 해결 | 잠금에 소유 토큰을 적고 자기 것일 때만 지우며, 낡은 잠금은 rename으로 치운다. 다만 `stat`과 `rename` 사이는 여전히 원자적이지 않다: 두 대기자가 같은 낡은 잠금을 본 뒤 한쪽이 치우고 새 잠금을 만들면, 다른 쪽의 rename이 그 새 잠금에 성공해 둘 다 들어간다(`common.py:75-80`). 1회차 근거의 경우가 좁아졌을 뿐 남아 있다. |
| 20 | 낮음 | 해결 | `outcome("PostToolUse", {"tool_response": "Exit code 1\nboom"})`이 `("fail", 1, "boom")`이다. |
| 21 | 낮음 | 해결 | 앞 3줄에서 `Exit code N`을 찾는다: `"Command timed out after 2m 0s\nExit code 143"`이 `fail, 143`. 못 찾은 경우의 말이 "종료 코드를 얻지 못함"으로 바뀌었다. |
| 22 | 낮음 | 해결 | `hook.py`가 dict가 아닌 입력을 `{}`로 바꾸고 `main` 전체를 `try`로 감싼다. `test_hook_never_fails_the_agent`(`[1, 2]`, `"text"`, 깨진 JSON) 통과. |
| 23 | 낮음 | 해결 | `load_ledger_lib`과 `hook.py`가 import 전에 `sys.dont_write_bytecode = True`를 둔다. |
| 24 | 낮음 | 해결 | `bind`가 첫 호출에서 `/api/capabilities`의 `protocol == 1`을 확인하고 다르면 쓰지 않고 알린다. |
| 25 | 낮음 | 해결 | README '한계'에 note가 `author: "agent"`로 남고 요약과 뷰어에 섞이며 `[Tracemark]`와 `via`로만 구별된다고 적혀 있다. |
| 26 | 낮음 | 해결 | Hook 명령이 `sys.executable`의 경로를 쓴다(`cli.py`의 `PYTHON`). README에도 적혀 있다. |
| 27 | 낮음 | 해결 | (a) `replay.py`가 `result.md`를 쓰고 파일이 있다. (b) README와 AGENTS가 시연 프로젝트는 시스템 임시 폴더에 생긴다고 적는다. (c) `docs/run_record.md`가 생겼고 칸이 `recorder.record`와 맞는다. |

해결 24, 일부 해결 2(3, 19), 미해결 0.

## 새 지적 (수정으로 생긴 높음만)

없음.

## 확인하지 못한 것

- 대화 기록(transcript)은 저장소에 없어 `audit-runs`를 다시 돌리지 못했다. 기준 1은 `audit_runs.json`과 `runs.jsonl`, `sessions.json`의 일치로만 확인했다. 세션 프로젝트(시스템 임시 폴더)와 그 `checked.json`도 읽지 않았다(작업 범위 밖).
- `replay/replay.py`와 `scenario/run_sessions.py`는 돌리지 않았다(서버를 띄우고 파일을 만듦). 결과는 `evidence/m1/`의 기록으로만 보았다. 재생 기록은 e7d8a2b에서 만든 것이고 e7d8a2b와 e35313a 사이에는 evidence 파일만 다르다.
- Hook 문서(https://code.claude.com/docs/en/hooks)는 이번 회차에 다시 읽지 않았다. `run_in_background`일 때 PostToolUse가 언제 도는지, 실행 중 취소 때의 입력은 1회차와 같이 확인하지 못한 상태다. 새 `background` 상태는 이 가정 위에 있다.
- 지적 6(20개 나눠 보내기)과 지적 12(이미 붙은 note 건너뛰기)는 그 경우를 지나는 시험이나 재생이 없어 코드 읽기로만 판단했다.
- 지적 19에 남은 경합과, Binder 잠금을 30초 넘게 쥐는 경우(라운드 대기 20초에 재시도가 겹칠 때 다른 대기자가 낡은 잠금으로 보고 치움)는 재현하지 않았다.
- 서브에이전트의 셸 호출이 어느 대화 기록에 남는지는 여전히 확인하지 못했다. 이번 네 세션은 `subagent_stats.spawned`가 모두 0이라 해당이 없다.
- 1회차 지적 27개와 a27cce9 이후의 변경만 보았고, 프로젝트 전체를 다시 검토하지 않았다. 중간 이하의 새 문제는 위 표의 '남은 것'에 적은 것 말고는 찾지 않았다.
