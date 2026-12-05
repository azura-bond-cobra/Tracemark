# 두 번째 마일스톤: 커밋과 Stale과 verify

계획(`docs/plan.md`)의 3~4주 차 몫이다: 파일 내용 해시로 Stale 판정과 Contract로의 전파, Commit Binder, `tracemark verify`, CI 한 단계. 이 문서는 끝난 것부터 채운다.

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

## 4. 남은 것

- `tracemark verify`: 바뀐 파일마다 Stale이 아닌 통과 Evidence가 있는지, trailer 없는 커밋이 있는지 `committed/runs.jsonl`과 `ledger.jsonl`로 본다.
- CI 한 단계(읽기 전용).
