# 첫 마일스톤: Evidence가 실제 실행과 묶인다

계획(`docs/plan.md`, 실습 과제 1 제안서 5절)의 첫 마일스톤 기준과, 그 기준을 확인한 방법과 결과다.

- Goal: Claude Code로 3-tank를 만드는 동안 Evidence가 실제 실행과 묶인다
- 범위 밖: Stale 전파, 커밋 결속, CI, Codex

## 1. 기준

| # | 계획의 기준 | 확인에 쓰는 문장 | 고친 까닭 |
| --- | --- | --- | --- |
| 1 | 대화 기록의 Bash와 PowerShell 호출을 `tool_use_id`로 `runs.jsonl`과 맞대어 누락 0(성공과 실패 모두, 취소한 호출은 뺌) | `scenario/run_sessions.py`로 연 Claude Code 세션 넷의 대화 기록에 있는 Bash·PowerShell `tool_use` 전부(거부·취소로 실행되지 않은 호출은 뺌)가 같은 `tool_use_id`로 `runs.jsonl`에 있고(누락 0), 기록의 통과·실패가 그 호출의 `tool_result`와 같으며, 실패한 호출이 1건 이상 들어 있다 | 원문은 어느 대화 기록을 몇 개 볼지 정하지 않아 판정 대상이 없었고, 실패가 한 건도 없으면 실패 기록을 확인했다고 할 수 없다 |
| 2 | 재생한 Evidence 제출 20건 가운데 인용한 10건은 그대로, 인용 없는 10건에는 모두 "Unbacked" note | 그대로 (`replay/replay.py`의 A 10건, B 10건) | |
| 3 | 실패한 실행을 인용하며 `통과`라 쓴 5건에 모두 불일치 note | 그대로 (`replay/replay.py`의 C 5건) | |
| 4 | simple ledger 파일의 git diff 0, 새 사건의 author가 모두 adapter | 프로젝트의 `.ledger/` 파일 14개가 강의 첨부 zip과 바이트 단위로 같고, Tracemark가 만든 원장 사건 가운데 commit 사건은 모두 `author: adapter`, `via: tracemark`이고 그 commit이 담은 note 사건은 모두 `via: tracemark`, `client: tracemark`다 | simple ledger 서버는 adapter가 옮긴 명령의 사건을 `author: "agent"`로 남기고 `adapter`는 commit 사건에만 붙여서(`server.py`의 `commit`), 원문대로는 참이 될 수 없었다 |

Stop when(1주 첫날 `Exit code N`을 얻지 못하면 종료 코드 대조를 실행 유무 대조로 줄임): 공식 문서가 PostToolUseFailure의 `error` 첫 줄을 `Exit code N`이라 적고 있고(https://code.claude.com/docs/en/hooks, 2026-11-30 확인), 실제 세션에서 얻는지는 기준 1의 실패 호출로 확인한다.

## 2. 결과

결과는 이 문서의 3절과 `evidence/m1/`에 쌓는다.
