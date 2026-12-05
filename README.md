# Tracemark

Tracemark는 10주차 강의의 simple ledger에 붙는 확장이다. 코딩 에이전트(Claude Code)가 Ledger에 남기는 Evidence 항목을 실제로 실행된 셸 명령의 기록에 묶는다. simple ledger의 서버는 Evidence의 "검사한 것"을 에이전트가 쓴 글로만 받아서, 그 검사가 실제로 실행됐는지와 통과했는지는 보지 않는다. Tracemark는 그 빈칸을 채운다.

## 하는 일

| 구성요소 | 붙는 자리 | 하는 일 |
| --- | --- | --- |
| Run Recorder | Claude Code의 PostToolUse, PostToolUseFailure Hook (matcher `Bash\|PowerShell`) | 셸 호출마다 명령(비밀 가림), 종료 상태, 출력 해시, HEAD, 그 시점에 HEAD와 다른 파일의 git blob 해시(지워진 파일은 null)를 `.tracemark/runs.jsonl`에 덧붙이고, 실행 ID(X-01 …)를 `additionalContext`로 에이전트에게 알린다. 형식은 `docs/run_record.md` |
| Evidence Binder | UserPromptSubmit Hook | 다음 프롬프트 때 Ledger의 새 Evidence를 `runs.jsonl`과 대조한다. 인용한 실행 ID가 없으면 "Unbacked", 실패한 실행을 통과로 인용하면 "불일치", 다른 라운드의 Evidence가 이미 통과 근거로 쓴 실행을 다시 인용하면 "재사용", 받치는 Contract의 Done when에 적힌 시험 명령(백틱 안의 `python -m unittest test_tank` 같은 것)을 돌린 실행을 통과로 인용하지 않았으면 "등록 시험 명령 아님" note를 Ledger의 adapter 쓰기 길로 남기고 에이전트에게 알린다 |
| Stale Propagator | Claude Code의 SessionStart Hook, Evidence Binder와 같은 UserPromptSubmit Hook | Evidence가 기댄 파일(`files`와 기준 실행이 부른 시험 파일)의 내용이 인용한 실행 때와 지금 다르면 그 Evidence를 Stale로, `links`로 이어진 Contract를 "Evidence 다시 필요"로 판정한다. 커밋이 아니라 내용 해시로 판정하므로 시험한 뒤 커밋해도 Stale이 되지 않는다. 세션 안내에 목록을 넣고, 새로 생긴 Stale은 adapter 길의 note로 한 번 남긴다 |
| Commit Binder | git의 pre-commit, commit-msg, post-commit Hook (`core.hooksPath`가 가리키는 `.githooks/`) | 커밋할 때 그때까지의 실행 기록 전부를 `.tracemark/committed/runs.jsonl`로 커밋에 함께 넣고, 커밋이 바꾼 파일이 속한 Ledger 항목을 `Ledger-Refs: C-01, E-03` trailer로 붙인다. 항목은 파일마다 그 파일을 `files`에 둔 가장 새 Evidence, 그 Evidence가 `links`로 받치는 열린 Contract, 그 파일을 `files`에 둔 열린 Contract다. 어느 항목에도 속하지 않는 커밋에는 `Ledger-Refs: none`을 붙인다. Ledger 서버 없이 `.ledger/ledger.jsonl`을 읽고, 커밋을 막지 않는다 |
| `tracemark verify` | 명령, CI의 한 단계 | 한 커밋의 원장, 커밋된 실행 기록, 파일 내용만 읽고 두 가지를 본다: 범위의 모든 커밋에 trailer가 있는가, 범위가 바꾼 파일마다 fresh이고 인용이 맞고 통과한 실행에 기댄 Evidence가 있는가. 아니면 종료 코드 1로 실패한다. Tracemark에서 무엇을 막는 곳은 이것 하나다 |

simple ledger의 코드, `config.json`의 kinds, 원장 형식은 바꾸지 않는다. Tracemark의 기록은 새 파일 `runs.jsonl`, adapter 길의 `note`, 커밋의 trailer로만 들어간다. GitHub Actions에서 verify를 돌리는 CI 단계는 다음 단계다(`docs/plan.md`, `docs/milestone2.md`).

## 붙이기

준비물: Python 3.9 이상, git, simple ledger가 붙은 프로젝트(`vendor/simple_ledger.zip`, 강의 첨부 원본).

```
python -m tracemark install <프로젝트>
```

이 명령이 하는 일:

- `<프로젝트>/.claude/settings.json`에 Claude Code Hook 넷(PostToolUse, PostToolUseFailure, UserPromptSubmit, SessionStart)을 더한다. Hook은 이 명령을 돌린 Python으로 불린다. Ledger의 Hook은 그대로 둔다.
- `.gitignore`에 `.tracemark/*`와 `!.tracemark/committed/`를 더한다. simple ledger의 Stop Hook은 git이 무시하지 않는 파일의 변화를 보고 기록을 되묻는다. 그래서 셸 명령마다 바뀌는 `runs.jsonl`은 git 밖에 두고, 커밋 때만 바뀌는 `committed/runs.jsonl`만 git에 넣는다. 커밋은 HEAD를 바꿔 어차피 Stop Hook의 비교값을 바꾸므로 되묻기가 늘지 않는다(`docs/milestone2.md`).
- Commit Binder의 git Hook 셋을 `.githooks/`에 쓰고 `core.hooksPath`를 그리로 돌린다. Hook 파일에는 이 PC의 경로가 들어가지 않는다. Python과 Hook 스크립트의 경로는 이 clone의 git 설정(`tracemark.python`, `tracemark.hook`)에만 남는다. 프로젝트가 git 저장소의 맨 위가 아니거나, `core.hooksPath`가 이미 다른 곳을 가리키거나, `.git/hooks`에 쓰고 있는 Hook이 있으면 git Hook은 설치하지 않고 까닭을 출력한다.

프로젝트를 새로 clone했으면 이 명령을 다시 돌린다. 그 전에는 git Hook이 아무것도 하지 않는다. 그다음 Claude Code를 그 폴더에서 다시 띄우면 된다.

에이전트는 셸 명령을 실행할 때마다 도구 결과 옆에서 `[Tracemark] 이 실행을 X-03로 기록함 (exit 0, 통과 ...)`을 받고, Evidence의 "검사한 것"에 `X-03 통과`처럼 인용한다.

## 명령

```
python -m tracemark runs <프로젝트>                       실행 기록 목록
python -m tracemark stale <프로젝트> [--json OUT]          Evidence와 Contract마다 Stale 판정
python -m tracemark verify <프로젝트> [--rev R] [--base B] [--only GLOB] [--skip GLOB] [--json OUT]
                                                          커밋 범위의 trailer와 바뀐 파일의 Evidence 검사 (실패면 종료 코드 1)
python -m tracemark audit-runs <프로젝트> [--json OUT]     대화 기록의 셸 호출과 runs.jsonl 대조 (누락, 상태 불일치)
python -m tracemark check-ledger <프로젝트> --zip vendor/simple_ledger.zip [--json OUT]
                                                          Ledger 코드가 원본과 같은지, Tracemark 사건이 adapter 길로 들어왔는지
python replay/replay.py [--out D]                         Evidence 제출 25건 재생 (마일스톤 기준 2~4, 기본 출력은 evidence/m1/replay)
python replay/stale_replay.py [--out D]                   Stale 전파 재생 (실제 Ledger 서버, 기본 출력은 evidence/m2/stale_replay)
python replay/verify_replay.py [--out D]                  verify 실패와 통과 재생 (실제 Ledger 서버, 기본 출력은 evidence/m2/verify_replay)
python scenario/run_sessions.py                           3-tank를 Claude Code 세션 넷으로 만드는 시나리오 (기준 1, 4)
python scenario/stop_probe.py [--out F]                  Commit Binder가 Ledger Stop Hook의 비교값을 새로 바꾸지 않는지
python -m unittest discover tests                         단위 시험
```

## 폴더

| 경로 | 내용 |
| --- | --- |
| `tracemark/` | `recorder.py`(Run Recorder), `binder.py`(Evidence Binder), `stale.py`(Stale Propagator), `commit.py`(Commit Binder), `verify.py`(`tracemark verify`), `hook.py`(Claude Code Hook 진입점), `githook.py`(git Hook 진입점), `cli.py`(명령), `common.py`(경로, 잠금, 비밀 가림, git, 원장 읽기) |
| `replay/` | Evidence 제출 25건 재생, Stale 전파 재생, verify 재생, 실행 ID 재사용과 등록 시험 명령 재생 |
| `scenario/` | 3-tank 시연 세션 |
| `tests/` | 단위 시험 |
| `evidence/m1/` | 첫 마일스톤 점검의 출력 |
| `evidence/m2/` | 두 번째 마일스톤 점검의 출력 |
| `docs/` | 계획, 마일스톤 기준과 결과 |
| `vendor/simple_ledger.zip` | 10주차 강의 첨부 원본 (SHA-256 `c26e1d3f209c7391ed758146f2c5e4ae09605f7b3c044bae90a0328c80ee0638`) |
| `work/` | 재생이 만드는 프로젝트와 Inspection용 worktree (git 제외). 시연 프로젝트는 이 저장소의 CLAUDE.md가 닿지 않도록 시스템 임시 폴더에 만든다 |

## 한계

- 셸을 쓸 수 있는 에이전트가 `runs.jsonl`을 직접 고치는 일은 막지 못한다.
- 시험 자체의 질(아무것도 확인하지 않는 시험)은 보지 않는다. 등록 시험 명령 대조는 Contract가 Done when에 시험 명령을 적었을 때만 한다. 명령이 맞는지는 낱말로 보므로, 같은 일을 다른 꼴로 부른 명령(`python -X utf8 -m unittest`)은 다른 명령으로 본다.
- 같은 실행을 한 답(라운드)의 Evidence 여럿이 인용하는 것은 재사용으로 보지 않는다.
- Stale은 Evidence가 적은 파일과 명령이 부른 시험 파일만 본다. 그 파일이 부르는 다른 파일(간접 의존)이 바뀐 것은 잡지 못한다. Decision으로는 퍼뜨리지 않는다.
- 대조는 다음 프롬프트 때 한다. 세션의 마지막 답에 남긴 Evidence는 다음 세션의 첫 프롬프트 때 대조된다.
- Tracemark의 note는 simple ledger의 adapter 길로 들어가서 원장에는 `author: "agent"`로 남는다(그 commit 사건만 `author: "adapter"`). 라운드의 "Agent가 남긴 사건"과 뷰어에 에이전트의 note처럼 섞이고, 글머리 `[Tracemark]`와 `via: "tracemark"`로만 구별된다.
- `git commit --no-verify`로 만든 커밋은 Commit Binder를 거치지 않아 실행 기록과 trailer가 빠진다. `tracemark verify`가 그 커밋을 실패로 보고한다. merge 커밋은 verify가 보지 않는다.
- verify는 커밋된 원장만 읽는다. 커밋한 뒤 남긴 Evidence는 원장을 다시 커밋해야 verify에 보인다.
- trailer의 Evidence는 커밋할 때 원장에 있던 것이다. 에이전트는 보통 커밋한 뒤 답 끝에 Evidence를 남기므로, trailer는 그 커밋이 건드린 파일을 앞서 받친 Evidence를 가리킨다.
- 낡은 잠금을 치울 때 두 대기자가 겹치면 둘 다 들어갈 수 있다(Inspection 2회차 지적 19). 30초 넘게 잠금을 쥔 Hook이 있을 때만 생긴다.
