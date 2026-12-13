# 두 번째 마일스톤: 커밋과 Stale과 verify

계획(`docs/plan.md`)의 3~5주 차 몫이다: 파일 내용 해시로 Stale 판정과 Contract로의 전파, Commit Binder, `tracemark verify`, CI 한 단계, 실행 ID 재사용과 등록 시험 명령 대조. 이 문서는 끝난 것부터 채운다.

## 1. 바뀐 요구: 실행 기록은 커밋할 때 git에 남긴다

계획(실습 과제 1 제안서 3.3절)은 `runs.jsonl`을 Ledger처럼 git에 넣기로 했고, 3.4절은 CI가 저장소의 `ledger.jsonl`과 `runs.jsonl`만 읽는다고 했다. 첫 마일스톤에서 `.tracemark/` 전체를 git 밖에 두면서(`docs/milestone1.md` 3절) 이 둘이 함께 성립하지 않게 됐다.

2026-12-05에 정한 길: Commit Binder가 커밋할 때 그때까지의 실행 기록 전부를 `.tracemark/committed/runs.jsonl`로 그 커밋에 넣는다. `tracemark verify`와 CI는 이 파일과 `ledger.jsonl`을 읽는다. 셸 명령마다 바뀌는 `.tracemark/runs.jsonl`은 계속 git 밖에 둔다.

| 정한 것 | 까닭 |
| --- | --- |
| 인용된 실행만이 아니라 전부 | 에이전트는 보통 커밋한 뒤 답 끝에 Evidence를 남긴다. 커밋 때 인용된 것만 넣으면 그 뒤에 인용된 실행을 CI가 찾지 못한다. 인용되지 않은 실행을 보이는 일(제안서 3.4절)에도 전부가 필요하다 |
| 파일 하나 | 실행 ID가 저장소 안에서 하나로 이어지고, 커밋마다 파일이 늘지 않는다 |
| pre-commit에서 쓰고 `git add` | commit-msg는 트리가 이미 만들어진 뒤라 파일을 넣기에 늦다(탐색 시험에서 파일이 `??`로 남음) |
| post-commit에서 다시 `git add` | `git commit <경로>`는 임시 색인으로 만들어져, 그대로 두면 실제 색인에 파일이 지워진 것과 추적되지 않은 것으로 남는다 |

공개되는 것: 실행 기록의 칸 그대로다(`docs/run_record.md`). 명령은 비밀 꼴을 가리고 홈 경로를 `~`로 바꾼 것이고, 출력은 해시와 줄 수만 남는다. Claude Code의 세션 ID가 들어 있다.

### Stop Hook이 되묻기를 늘리지 않는다는 근거

simple ledger의 Stop Hook은 라운드 시작과 끝의 `git_snapshot()`(`.ledger/lib.py`)을 견주고, 바뀌었는데 답 끝에 ledger 블록이 없으면 기록을 되묻는다. 그 값에는 HEAD가 들어 있어서, 커밋한 라운드는 Tracemark가 없어도 '바뀜'이다. 기록 파일은 커밋 때만 바뀌므로 새로 '바뀜'이 되는 라운드가 없다.

`scenario/stop_probe.py`가 이 함수를 고치지 않고 불러 확인한다. 결과는 `evidence/m2/stop_probe.md`다.

| 경우 | 지문 |
| --- | --- |
| Tracemark 없음: 고치고 커밋, 커밋만 | 바뀜 |
| Tracemark: 셸 실행만 | 같음 |
| Tracemark: 고치고 커밋, 커밋만, 경로를 지정한 커밋 | 바뀜 (Tracemark 없을 때와 같음). 끝난 뒤 작업 트리 깨끗 |
| Tracemark: 커밋한 다음 라운드, 셸 실행만 | 같음 |

이 시험은 Claude Code 세션을 띄우지 않았다. Stop Hook이 견주는 함수만 불렀다.

## 2. Commit Binder

`tracemark/commit.py`, 진입점 `tracemark/githook.py`. `python -m tracemark install`이 `.githooks/`에 Hook 셋을 쓰고 `core.hooksPath`를 돌린다. Hook 파일은 이 PC의 경로를 담지 않고, Python과 Hook 스크립트의 경로를 clone마다의 git 설정(`tracemark.python`, `tracemark.hook`)에서 읽는다. 설정이 없는 clone에서는 아무것도 하지 않는다.

`Ledger-Refs` trailer에 넣는 항목: 커밋이 바꾼 파일마다 그 파일을 `files`에 둔 가장 새 Evidence, 그 Evidence가 `links`로 받치는 열린 Contract, 그 파일을 `files`에 둔 열린 Contract. 원장은 서버 없이 `.ledger/ledger.jsonl`을 서버와 같은 규칙(`add`, `set`의 `links_add`, `files_add`, `fields_set`, `note`)으로 접어 읽는다(`common.ledger_entries`). 닫힌 상태는 `config.json`의 `closed`를 따른다.

| 확인 | 방법 | 결과 |
| --- | --- | --- |
| 커밋이 실행 기록 전부를 싣고 작업 트리가 깨끗함 | 단위 시험 `test_commit_carries_every_run_and_leaves_a_clean_tree` | 통과 |
| 경로를 지정한 커밋 뒤에도 깨끗함 | `test_path_limited_commit_is_restaged` | 통과 |
| `--no-verify`는 기록 파일과 trailer를 남기지 않음 | `test_no_verify_skips_the_run_file_and_trailer` | 통과 |
| trailer 항목 규칙(닫힌 Contract 뺌, `files_add` 반영, 관계없는 파일은 trailer 없음) | `test_trailer_names_the_entries_of_the_changed_files` | 통과 |
| 설치 전 clone은 커밋을 그대로 둠 | `test_fresh_clone_without_config_commits_untouched` | 통과 |
| 쓰고 있는 Hook이나 다른 `core.hooksPath`가 있으면 설치하지 않음 | `test_install_refuses_active_hooks_and_other_hooks_path` | 통과 |
| `.gitignore`의 다른 줄을 지키고 두 번 설치해도 같음 | `test_install_keeps_other_gitignore_lines` | 통과 |
| simple ledger가 붙은 실제 프로젝트 | `replay/replay.py`가 만든 프로젝트(Evidence 25건)에서 `tank.py`를 고쳐 한 번 커밋 | 커밋에 실행 기록 15건이 실리고 trailer `Ledger-Refs: C-01, E-25`. 재생의 기준 2~4는 그대로 통과 |

## 3. Stale Propagator

`tracemark/stale.py`. 강의의 simple ledger는 Stale을 꺼 두었다(`server.py`의 `STALE = False`, "기록하고 나서 커밋하면 그 라운드의 항목이 모두 걸림"). Tracemark는 커밋이 아니라 파일 내용으로 판정해서 이 문제를 피한다.

| 정한 것 | 내용 |
| --- | --- |
| 판정 근거 | Evidence의 `files`와, 기준 실행의 명령이 부른 시험 파일(이름이 `test`로 시작, `_test.py`로 끝남, `tests/` 아래. `tests.test_b` 같은 모듈 이름도 경로로 읽음) |
| 기준 실행 | Evidence가 인용한 실행 가운데 통과한 가장 새 것, 없으면 인용한 가장 새 것 |
| 그때 내용 | 기준 실행 기록의 `files`에 있으면 그 해시, 없으면 그 실행의 HEAD에 있던 blob, 둘 다 없으면 "없던 파일" |
| Stale | 지금 작업 트리의 내용 해시가 그때와 다른 경로가 하나라도 있음. 경로가 사라져도 Stale |
| 판정 불가 | `files`가 빈 Evidence, 인용한 실행이 기록에 없는 Evidence |
| Contract로 전파 | Contract에 `links`로 이어진 Stale Evidence의 바뀐 경로를, 같은 Contract에 이어진 더 뒤의 fresh Evidence가 덮지 않으면 "Evidence 다시 필요" |
| 대신한 Evidence | Stale Evidence의 바뀐 경로를 모두 더 뒤의 fresh Evidence가 덮으면 그 ID를 `superseded_by`로 두고 세션 안내에서 뺀다 |
| 보이는 곳 | SessionStart Hook의 세션 안내, 다음 프롬프트 때 adapter 길의 note(Evidence와 Contract마다 바뀐 경로의 묶음이 새로 생길 때 한 번), `python -m tracemark stale` |
| 실행 기록 | `committed/runs.jsonl`과 `runs.jsonl`을 합쳐 읽는다. 새로 clone한 저장소와 CI는 커밋된 파일만으로 같은 판정을 한다 |

Decision으로의 전파는 하지 않는다(계획의 줄이는 순서 1). Stale은 표시만 하고 아무것도 막지 않는다.

| 확인 | 방법 | 결과 |
| --- | --- | --- |
| 시험한 뒤 커밋해도 fresh | `test_commit_after_the_check_keeps_evidence_fresh` | 통과 |
| 시험한 뒤 고치면 Evidence와 Contract가 Stale, 세션 안내와 SessionStart Hook 출력에 나옴, 되돌리면 fresh | `test_edit_after_the_check_makes_evidence_and_contract_stale` | 통과 |
| 명령이 부른 시험 파일이 근거에 들어가고, 시험 파일이 아닌 모듈은 들어가지 않음 | `test_test_files_named_by_the_command_count` | 통과 |
| 같은 Contract의 더 뒤 fresh Evidence가 전파를 거둠, 다른 Contract의 Evidence는 거두지 않음 | `test_later_fresh_evidence_on_the_same_contract_clears_it`, `test_fresh_evidence_on_another_contract_does_not_clear_it` | 통과 |
| 사라진 경로는 Stale, 근거 없는 Evidence는 판정 불가, 실패로 인용한 실행도 기준이 됨 | `test_gone_path_is_stale_and_missing_basis_is_unknown` | 통과 |
| 새 clone이 커밋된 실행 기록만으로 판정 | `test_a_fresh_clone_judges_from_the_committed_runs` | 통과 |
| note는 바뀐 경로의 묶음이 새로 생길 때 한 번 | `test_binder_notes_each_new_stale_state_once`(Ledger 서버 대신 원장 파일을 쓰는 가짜 `lib.py`) | 통과 |
| simple ledger가 붙은 실제 프로젝트 | `replay/stale_replay.py`: 실제 서버, `tracemark install`, 실제로 돌린 시험. 고치고 시험하고 커밋한 뒤 fresh, 시험 없이 다시 고치면 E-01 Stale과 C-01 "Evidence 다시 필요" note 한 번씩, 새 시험을 인용한 E-02 뒤 C-01 풀림, 기준 4 통과 | 통과, `evidence/m2/stale_replay/` |
| 첫 마일스톤의 재생 기준 2~4 (기준 4에 "Stale note가 붙은 항목이 Binder가 남긴 것과 같음"을 더함) | `replay/replay.py --out evidence/m2/replay` | 통과, `evidence/m2/replay/` |

## 4. tracemark verify

`tracemark/verify.py`, `python -m tracemark verify <프로젝트>`. 계획에서 무엇을 막는 유일한 곳이다. Ledger에 쓰지 않고, 결과는 종료 코드(통과 0, 실패 1, 범위를 정하지 못함 2)와 `--json` 파일로 남긴다.

| 정한 것 | 내용 |
| --- | --- |
| 읽는 것 | 한 커밋(기본 HEAD)의 `.ledger/ledger.jsonl`, `.tracemark/committed/runs.jsonl`, 파일 내용. 작업 트리와 Ledger 서버는 읽지 않는다. 그래서 로컬 실행과 새 clone(CI)의 답이 같다 |
| 범위 | `<base>..<rev>`의 merge가 아닌 커밋. `--base`가 없으면 Commit Binder의 Hook(`.githooks/commit-msg`)을 처음 넣은 커밋부터 |
| 검사 1: trailer | 범위의 모든 커밋에 `Ledger-Refs` trailer가 있다. Commit Binder는 이제 어느 항목에도 속하지 않는 커밋에도 `Ledger-Refs: none`을 붙이므로, trailer가 없으면 Commit Binder를 거치지 않은 커밋이다(`--no-verify`, install 전 clone) |
| 검사 2: Evidence | 범위가 더하거나 고친 파일 가운데 `<rev>`에 남은 것마다, 그 파일을 근거로 둔 Evidence 가운데 `<rev>`의 내용에 대해 fresh이고, 인용이 Evidence Binder의 대조(`binder.judge`)를 통과하고, 기준 실행이 통과인 것이 하나 이상 있다 |
| 건너뛰는 파일 | Ledger와 Tracemark와 Hook 설정 폴더(`.ledger/`, `.tracemark/`, `.claude/`, `.codex/`, `.agents/`, `.githooks/`, `.github/`), `.gitignore`, `.gitattributes`, Markdown, LICENSE. `--only`, `--skip`(glob, 여러 번)으로 바꾼다 |
| 실패 보고 | 파일마다 그 파일을 둔 Evidence가 왜 받치지 못하는지(Stale과 바뀐 경로, 판정 불가, Unbacked, 불일치, 기준 실행이 통과 아님, Evidence 없음) |

에이전트는 보통 커밋한 뒤 답 끝에 Evidence를 남기므로, 마지막 커밋의 Evidence는 원장을 다시 커밋해야 verify에 보인다. 이것은 의도한 동작이다: 원장에 커밋되지 않은 Evidence는 CI가 볼 수 없다.

| 확인 | 방법 | 결과 |
| --- | --- | --- |
| 받친 변경은 통과, 명령의 종료 코드 0 | `test_a_backed_change_passes` | 통과 |
| Evidence 뒤에 고친 파일은 실패, 작업 트리에만 있는 새 Evidence는 세지 않음, 새 Evidence를 커밋하면 통과 | `test_an_edit_after_the_evidence_fails_until_new_evidence` | 통과 |
| 근거 없는 Evidence, 실패한 실행을 통과로 인용한 Evidence, Evidence 없는 파일은 실패 | `test_unbacked_mismatched_and_missing_evidence_fail` | 통과 |
| `--no-verify` 커밋은 trailer 없음으로 실패 | `test_a_commit_without_the_binder_fails` | 통과 |
| 작업 트리의 변경과 원장 파일을 읽지 않음 | `test_reads_the_commit_not_the_work_tree` | 통과 |
| `--only`, `--skip` | `test_only_and_skip_narrow_the_files` | 통과 |
| 새 clone의 답이 같음 | `test_a_fresh_clone_gives_the_same_answer` | 통과 |
| Commit Binder 설치 커밋이 없으면 `--base`를 요구 | `test_no_install_commit_needs_a_base` | 통과 |
| 관계없는 커밋의 trailer가 `none` | `test_trailer_names_the_entries_of_the_changed_files` | 통과 |
| simple ledger가 붙은 실제 프로젝트 | `replay/verify_replay.py`: 실제 서버, 실제로 돌린 시험, 단계마다 verify를 따로 실행. 고치고 시험하고 기록 커밋(통과), 시험 없이 고쳐 커밋(실패, E-01 Stale), 새 시험을 인용한 E-02 커밋(통과), `--no-verify` 커밋(실패, trailer 없음) | 통과, `evidence/m2/verify_replay/` |

## 5. 실행 ID 재사용과 등록 시험 명령 대조

계획의 5주 차 몫이다. 제안서 3.1절 ②의 대조 넷 가운데 첫 마일스톤에서 미룬 둘이고, 실습 과제 1의 위험 검토(Opus 5.5)가 든 "`exit 0` 같은 빈 실행"과 "남의 실행 인용"을 막는다. `binder.judge`가 원장 전체를 받으면 이 둘도 본다. Evidence Binder(note)와 `tracemark verify`(받치지 못하는 까닭) 모두 같은 함수를 쓴다.

| 정한 것 | 내용 |
| --- | --- |
| 재사용 | 다른 라운드에서 먼저 쓴 Evidence가 이미 통과 근거로 인용한 실행은 근거로 세지 않는다. Evidence가 통과로 인용한 실행이 모두 그런 실행이면 note "재사용: X-01는 E-01가 이미 통과 근거로 인용함". 새 실행과 함께 옛 실행을 설명으로 적는 것("E-01의 기준(X-02)")은 괜찮다. 먼저 쓴 Evidence는 그대로 받친다. 처음 규칙(통과로 인용한 실행 하나라도 재사용이면 note)은 세 세션 시연에서 거짓 실패를 냈다(6절) |
| 같은 라운드는 함께 쓸 수 있음 | 시험 한 번이 여러 주장을 받치는 일은 흔하다(전체 시험 한 번으로 Contract 둘). 한 답에서 함께 쓴 Evidence는 같은 실행을 인용해도 된다. 라운드는 원장 사건의 `round`(없으면 `touched`의 첫 라운드)로 안다 |
| 실패 인용은 재사용이 아님 | 앞선 실패를 "X-03 실패 재현"처럼 다시 가리키는 것은 근거로 쓰는 것이 아니다 |
| 등록 시험 명령 | Evidence가 `links`로 받치는 Contract의 "Done when"에 시험 명령이 있으면, Evidence가 통과로 인용했고 실제로 통과한 실행 가운데 하나 이상이 그 명령을 돌렸어야 한다. 아니면 note "등록 시험 명령 아님" |
| 시험 명령을 찾는 법 | 백틱 안의 명령 가운데 알려진 실행기(python, pytest, npm, cargo, go, make 등)로 시작하는 것. 백틱이 없으면 글에서 실행기로 시작하는 부분을 한글, `;`, `,`, 끝의 "passes" 같은 말 앞에서 자른다. 백틱 없는 글에서는 go와 make를 실행기로 보지 않는다(보통 낱말이라서). 명령이 없는 Contract("test_tank 통과")는 대조하지 않는다 |
| 같은 명령으로 보는 법 | 등록 명령의 낱말이 실행한 명령 안에 차례로 이어져 있다. 따옴표, `\`와 `/`, 앞의 `./`, Python 경로(`C:\...\python.exe`, python3, py)는 같게 보고, `-m`이 아닌 옵션(`-q`, `-v`)은 양쪽에서 뺀다. `python -m pytest`와 `pytest`는 같다. `cd sim && ...`처럼 앞에 다른 명령이 붙어도 된다 |
| 대조하지 않는 것 | Evidence가 통과로 인용한 실행이 없거나 그 실행이 모두 실패했으면(이미 "불일치"), 등록 명령 대조는 하지 않는다 |
| 다시 대조하는 때 | Evidence Binder는 "검사한 것"이 바뀐 Evidence만 다시 대조한다. 나중에 Contract의 Done when을 바꿔도 앞서 대조한 Evidence에 note를 새로 달지 않는다. verify는 매번 원장 전체로 다시 판정한다 |

| 확인 | 방법 | 결과 |
| --- | --- | --- |
| 다른 라운드의 재인용은 재사용, 먼저 쓴 쪽은 그대로 | `test_a_run_cited_again_from_another_round_is_reuse` | 통과 |
| 새 실행 옆에 적은 옛 실행은 재사용이 아님, 재사용한 실행은 등록 명령도 채우지 못함 | `test_an_old_run_named_next_to_a_new_one_is_context_not_reuse` | 통과 |
| 같은 라운드의 공유, 실패의 재인용은 괜찮음 | `test_same_round_may_share_a_run_and_failures_may_be_cited_again` | 통과 |
| 원장 없이 부르면 앞의 두 대조만 | `test_without_the_ledger_only_the_first_two_checks_run` | 통과 |
| 백틱 명령, 옵션 차이, Python 경로, 앞의 `cd` | `test_registered_command_in_backticks` | 통과 |
| 글 속 명령 찾기, 명령 없는 Contract | `test_registered_command_in_plain_text_and_contracts_without_one` | 통과 |
| 실패 인용과 실패한 실행은 명령 대조를 하지 않음 | `test_failure_citations_and_failed_runs_skip_the_command_check` | 통과 |
| verify에서 재사용과 등록 명령 아닌 Evidence는 파일을 받치지 못함 | `test_reused_and_unregistered_runs_do_not_back_a_file` | 통과 |
| simple ledger가 붙은 실제 프로젝트 | `replay/week5_replay.py`: 실제 서버, 실제로 돌린 명령, Evidence Binder의 UserPromptSubmit Hook. 라운드 1의 E-01과 E-02가 함께 인용한 X-01은 그대로, 라운드 2에서 X-01을 다시 인용한 E-03은 재사용, `python --version`을 인용한 E-04는 등록 시험 명령 아님, 시험을 다시 돌린 E-05는 그대로. 실제 서버의 Evidence에 `round`가 있음도 확인 | 통과, `evidence/m2/week5_replay/` |

## 6. 세 세션 시연 (6주 차 최소 시연)

`scenario/three_sessions.py`. 계획이 끝까지 지킬 것으로 둔 최소 시연이다: Claude Code 하나로 3-tank를 세 세션(하루에 하나, 세션마다 새 대화)에 걸쳐 만들며 Unbacked, Stale, verify 실패와 통과를 보인다. 시연 프로젝트는 이 저장소의 `CLAUDE.md`가 닿지 않도록 시스템 임시 폴더에 만들고, 세션은 `claude -p`로 연다. 에이전트는 Evidence를 답 끝에(자기 커밋 뒤에) 남기므로, 세션마다 스크립트가 원장을 커밋한 뒤 `python -m tracemark verify`를 돌린다.

| 세션 | 프롬프트 | Tracemark가 한 일 |
| --- | --- | --- |
| 1 | C-01(Done when `` `python -m unittest test_tank` ``)을 열고 tank.py와 test_tank.py를 만들어 시험하고 커밋, README에 한 줄 더해 커밋, Evidence 둘(시험은 X-ID 인용, README는 "눈으로 읽어 확인함") | 셸 호출마다 X-ID를 알림 |
| 2 | k 기본값을 0.4로 바꾸고 커밋, 시험은 돌리지 않음 | 첫 프롬프트에서 E-02에 Unbacked note. 원장 커밋 뒤 verify 실패: `tank.py`, `test_tank.py` 모두 E-01 Stale |
| 3 | 세션 안내와 Tracemark 알림을 처리 | 세션 안내에 E-01 Stale과 C-01 "Evidence 다시 필요", 같은 내용의 note. 에이전트가 Done when 명령을 다시 돌려 새 실행을 인용한 Evidence를 남김. 원장 커밋 뒤 verify 통과 |

| 실행 | 결과 | 기록 |
| --- | --- | --- |
| 첫 실행 (3ed9684) | 세션 3 뒤 verify가 실패했다. 에이전트가 새 실행 X-06을 인용하며 "E-01의 기준(X-02)"을 설명으로 적었는데, 첫 재사용 규칙이 X-02를 재사용으로 잡았다(거짓 실패). 규칙을 고쳤다(5절의 재사용 행). 스크립트가 출력 JSON에 비밀 가림 전체를 적용해 숫자가 `***`로 바뀐 것도 고쳤고, 깨진 세션 결과 셋은 빼고 나머지는 같은 시연 프로젝트에서 다시 만들었다 | `evidence/m2/three_sessions_run1/` |
| 다시 실행 (f1d43c4) | 확인 8개 모두 통과: 세션 2의 Unbacked, 세션 2 뒤 verify 실패(E-01 Stale), 세션 3 안내의 Stale, 세션 3의 Stale note, 통과한 새 실행을 인용한 Evidence, 세션 3 뒤 verify 통과, 셸 호출 8건 누락 0과 상태 불일치 0, `check-ledger` | `evidence/m2/three_sessions/` |

시연에는 실패한 셸 호출이 없어서 첫 마일스톤 기준 1의 "실패 1건 이상" 조건은 보지 않는다. 그 조건은 첫 마일스톤의 세션 넷(`evidence/m1/sessions/`)에서 확인했다.

## 7. 남은 것

- CI 한 단계(읽기 전용): Tracemark 자신의 `.github/workflows/ci.yml`은 2026-12-13 공개 뒤 첫 실행(https://github.com/azura-bond-cobra/Tracemark/actions/runs/49089555912, 41efd9d)에서 Ubuntu와 Windows 모두 통과했다: 단위 시험, verify 재생(통과, Stale 실패, 통과, `--no-verify` 실패), 재사용과 등록 시험 명령 재생, Stale 재생. 재생 결과는 산출물 `tracemark-ci-<os>`로 남는다. 붙인 프로젝트용 `docs/ci/tracemark-verify.yml`은 아직 GitHub Actions에서 돌려 보지 않았다.
- Codex PostToolUse 기록기(5주 차의 다른 몫)는 줄이는 순서 2에 따라 뺀다.
