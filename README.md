# Tracemark

Tracemark는 10주차 강의의 simple ledger에 붙는 확장이다. 코딩 에이전트(Claude Code)가 Ledger에 남기는 Evidence 항목을 실제로 실행된 셸 명령의 기록에 묶는다. simple ledger의 서버는 Evidence의 "검사한 것"을 에이전트가 쓴 글로만 받아서, 그 검사가 실제로 실행됐는지와 통과했는지는 보지 않는다. Tracemark는 그 빈칸을 채운다.

## 하는 일 (첫 마일스톤 범위)

| 구성요소 | 붙는 자리 | 하는 일 |
| --- | --- | --- |
| Run Recorder | Claude Code의 PostToolUse, PostToolUseFailure Hook (matcher `Bash\|PowerShell`) | 셸 호출마다 명령(비밀 가림), 종료 상태, 출력 해시, HEAD, 그 시점에 HEAD와 다른 파일의 git blob 해시(지워진 파일은 null)를 `.tracemark/runs.jsonl`에 덧붙이고, 실행 ID(X-01 …)를 `additionalContext`로 에이전트에게 알린다. 형식은 `docs/run_record.md` |
| Evidence Binder | UserPromptSubmit Hook | 다음 프롬프트 때 Ledger의 새 Evidence를 `runs.jsonl`과 대조한다. 인용한 실행 ID가 없으면 "Unbacked", 실패한 실행을 통과로 인용하면 "불일치" note를 Ledger의 adapter 쓰기 길로 남기고 에이전트에게 알린다 |

simple ledger의 코드, `config.json`의 kinds, 원장 형식은 바꾸지 않는다. Tracemark의 기록은 새 파일 `runs.jsonl`과 adapter 길의 `note`로만 들어간다. Stale 전파, 커밋 trailer, CI 검사는 다음 마일스톤이다(`docs/plan.md`).

## 붙이기

준비물: Python 3.9 이상, git, simple ledger가 붙은 프로젝트(`vendor/simple_ledger.zip`, 강의 첨부 원본).

```
python -m tracemark install <프로젝트>
```

`<프로젝트>/.claude/settings.json`에 Hook 셋을 더하고(이 명령을 돌린 Python으로 Hook을 부름) `.gitignore`에 `.tracemark/`를 더한다. simple ledger의 Stop Hook은 git이 무시하지 않는 파일의 변화를 보고 기록을 되묻기 때문에, `runs.jsonl`은 git 밖에 둔다. Ledger의 Hook은 그대로 둔다. Claude Code를 그 폴더에서 다시 띄우면 된다.

에이전트는 셸 명령을 실행할 때마다 도구 결과 옆에서 `[Tracemark] 이 실행을 X-03로 기록함 (exit 0, 통과 ...)`을 받고, Evidence의 "검사한 것"에 `X-03 통과`처럼 인용한다.

## 명령

```
python -m tracemark runs <프로젝트>                       실행 기록 목록
python -m tracemark audit-runs <프로젝트> [--json OUT]     대화 기록의 셸 호출과 runs.jsonl 대조 (누락, 상태 불일치)
python -m tracemark check-ledger <프로젝트> --zip vendor/simple_ledger.zip [--json OUT]
                                                          Ledger 코드가 원본과 같은지, Tracemark 사건이 adapter 길로 들어왔는지
python replay/replay.py                                   Evidence 제출 25건 재생 (마일스톤 기준 2~4)
python scenario/run_sessions.py                           3-tank를 Claude Code 세션 넷으로 만드는 시나리오 (기준 1, 4)
python -m unittest discover tests                         단위 시험
```

## 폴더

| 경로 | 내용 |
| --- | --- |
| `tracemark/` | `recorder.py`(Run Recorder), `binder.py`(Evidence Binder), `hook.py`(Hook 진입점), `cli.py`(명령), `common.py`(경로, 잠금, 비밀 가림, git) |
| `replay/` | Evidence 제출 25건 재생 |
| `scenario/` | 3-tank 시연 세션 |
| `tests/` | 단위 시험 |
| `evidence/m1/` | 첫 마일스톤 점검의 출력 |
| `docs/` | 계획, 마일스톤 기준과 결과 |
| `vendor/simple_ledger.zip` | 10주차 강의 첨부 원본 (SHA-256 `c26e1d3f209c7391ed758146f2c5e4ae09605f7b3c044bae90a0328c80ee0638`) |
| `work/` | 재생이 만드는 프로젝트와 Inspection용 worktree (git 제외). 시연 프로젝트는 이 저장소의 CLAUDE.md가 닿지 않도록 시스템 임시 폴더에 만든다 |

## 한계

- 셸을 쓸 수 있는 에이전트가 `runs.jsonl`을 직접 고치는 일은 막지 못한다.
- 시험 자체의 질(아무것도 확인하지 않는 시험)은 보지 않는다.
- 대조는 다음 프롬프트 때 한다. 세션의 마지막 답에 남긴 Evidence는 다음 세션의 첫 프롬프트 때 대조된다.
- Tracemark의 note는 simple ledger의 adapter 길로 들어가서 원장에는 `author: "agent"`로 남는다(그 commit 사건만 `author: "adapter"`). 라운드의 "Agent가 남긴 사건"과 뷰어에 에이전트의 note처럼 섞이고, 글머리 `[Tracemark]`와 `via: "tracemark"`로만 구별된다.
- `runs.jsonl`은 아직 git 밖에 있다. 커밋과 함께 남기는 일은 4주 차의 Commit Binder에서 한다.
- 낡은 잠금을 치울 때 두 대기자가 겹치면 둘 다 들어갈 수 있다(Inspection 2회차 지적 19). 30초 넘게 잠금을 쥔 Hook이 있을 때만 생긴다.
