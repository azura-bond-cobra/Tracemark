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

Stop when(1주 첫날 `Exit code N`을 얻지 못하면 종료 코드 대조를 실행 유무 대조로 줄임): 해당하지 않았다. 공식 문서가 PostToolUseFailure의 `error` 첫 줄을 `Exit code N`이라 적고(https://code.claude.com/docs/en/hooks, 2026-11-30 확인), 시연 세션의 실패 호출 X-01(Bash)에서 `exit_code` 1을 얻었다.

## 2. 결과

| # | 확인 방법 | 커밋 | 결과 | 출력 |
| --- | --- | --- | --- | --- |
| 1 | `scenario/run_sessions.py`: `claude -p` 세션 넷(Contract 열기, 구현과 의도한 실패, 시험 추가, 요약)으로 3-tank를 만들고 `tracemark audit-runs`로 대조 | 7e4d2cb (코드는 987ffa6) | 통과. 셸 호출 6건(Bash 3, PowerShell 3, 통과 5, 실패 1) 모두 같은 `tool_use_id`로 기록, 누락 0, 상태 불일치 0, 대화 기록 4/4 | `evidence/m1/sessions/audit_runs.json` |
| 2 | `replay/replay.py`: 실제 명령 15개를 Hook에 넣고 Evidence 25건을 제출한 뒤 다음 프롬프트의 Binder 결과를 읽음. 인용 꼴은 A 10가지, C 5가지 | e7d8a2b | 통과. 인용 10건 note 없음 10/10, 인용 없는 10건 Unbacked 10/10 | `evidence/m1/replay/result.md` |
| 3 | 같은 재생 | e7d8a2b | 통과. 실패한 실행을 통과로 인용한 5건 불일치 5/5 | `evidence/m1/replay/result.md` |
| 4 | `tracemark check-ledger`: 재생 프로젝트와 시연 프로젝트 | e7d8a2b | 통과. 두 프로젝트 모두 `.ledger/` 14개 파일이 zip과 같고 kinds 그대로. 재생: commit 1건 author adapter, note 15건 via tracemark. 시연: Evidence 2건이 모두 인용과 맞아 Tracemark가 쓴 사건 0건(Binder 판정과 원장이 같음) | `evidence/m1/replay/result.json`, `evidence/m1/sessions/check_ledger.json` |
| 시험 | `python -m unittest discover tests` | e7d8a2b | 25개 통과 | `evidence/m1/unittest.txt` |

시연 세션에서 확인한 것: 에이전트는 도구 결과 옆의 `[Tracemark] 이 실행을 X-NN로 기록함`을 받아 Evidence에 `X-01 실패`, `X-02 통과`, `X-05 통과`로 인용했다. 셸 명령이 있었던 라운드 R-02, R-03은 "됨"으로 닫혔다(`.tracemark/`를 git 밖에 둔 뒤, 3절).

## 3. 계획과 달라진 것

계획(3.3절)은 `runs.jsonl`을 Ledger처럼 git에 넣기로 했다. simple ledger의 Stop Hook은 git이 무시하지 않는 파일이 바뀌면 블록을 되묻고 없으면 "누락"으로 닫는다(`lib.py`의 `git_snapshot`, `hooks.py`의 Stop). 셸 명령마다 `runs.jsonl`이 바뀌므로 기록할 것이 없는 라운드도 되묻게 된다(Inspection 1회차 지적 7). 그래서 `.tracemark/` 전체를 git 밖에 두었고, 커밋과 함께 남기는 일은 4주 차 Commit Binder로 옮긴다.

교차 검토 모델: 계획(4절)은 첫 마일스톤 뒤 Codex로 교차 검토하기로 했다. 이 PC의 Codex CLI 0.154는 ChatGPT 계정에서 `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6-luna`를 모두 거절해서(`model_not_in_accessible_catalog`), 작성 모델(Opus 5.5)과 다른 Fable 5.2를 새 세션으로 썼다.

## 4. Inspection

- 방법: `docs/inspection_brief.md`(정한 것과 만든 것을 맞대어 읽고 보고서 형식을 고정)를 Fable 5.2에게 새 세션으로 주고, 대상 커밋의 분리된 worktree에서 읽기 전용으로 돌렸다. 13주차 강의대로 라운드를 둘로 제한했다: 1회차 전체 검토, 2회차는 1회차 지적의 처리 확인.
- 1회차(a27cce9): `evidence/m1/inspection_round1.md`. 지적 27건(높음 5, 중간 10, 낮음 12). 기준 1은 판정 불가, 2는 가능, 3과 4는 조건부.
- 수정: 987ffa6, e7d8a2b. 인용을 절 단위로 읽음, 기준 1과 4 점검의 조건을 기준 문장에 맞춤, note를 20개씩 commit, `.tracemark/`를 git 밖으로, 비밀 가림 14가지 꼴, X-ID 재사용 방지, 잠금 소유 확인 등.
- 2회차(e35313a): `evidence/m1/inspection_round2.md`. 1회차 지적 27건 가운데 해결 24, 일부 해결 2, 미해결 0, 새 높음 지적 0. 기준 1~4 모두 판정 가능. 일부 해결 둘 가운데 지적 3(결과 절)은 이 문서의 2~4절로 채웠고, 지적 19(낡은 잠금을 치울 때의 경합)는 라운드 제한에 따라 README의 한계로 남겼다. 2회차가 '남은 것'으로 적은 낮음 넷(통과 실행에 실패 낱말만 있는 절, 고친 Evidence의 옛 note, `curl --user`, 비밀이 아닌 글의 가림)도 다음 마일스톤으로 넘긴다.
