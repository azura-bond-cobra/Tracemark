# 6주 계획

실습 과제 1에서 낸 제안서의 5절을 옮긴 것이다. 구성요소 설명은 README.md에 있다.


시연 프로젝트는 10주차 실습의 3-tank 시뮬레이터다.

| 주 | 할 일 | 남는 Evidence |
| --- | --- | --- |
| 1 | 첫날 사전 확인(PostToolUseFailure의 `Exit code N`, `additionalContext`로 X-ID 전달), 3-tank, Run record 형식, Run Recorder(성공과 실패), 시험 제출 25건 재생 스크립트 | 형식 문서, 기록기 단위 시험 |
| 2 | Evidence Binder의 두 대조(인용 유무, 종료 코드), `note` 기록 | 첫 마일스톤 시연 |
| 3 | 파일 내용 해시로 Stale 판정, Evidence에서 Contract로 전파, 세션 안내에 Stale 목록 | 전파 시험 사례 |
| 4 | Commit Binder, `tracemark verify` 로컬 실행, CI 한 단계(읽기 전용) | CI 실행 결과 |
| 5 | Codex PostToolUse 기록기, 등록 시험 명령과 ID 재사용 대조 | 도구별 시험 |
| 6 | Claude Code와 Codex로 3-tank를 사흘에 걸쳐 만드는 시나리오 시험, 시연(새 기능 없음) | 시연 녹화 |

일정이 밀릴 때 줄이는 순서: Decision으로의 전파, Codex 지원, CI 단계를 수동 실행으로. Antigravity는 처음부터 범위 밖이다(PostToolUse의 출력 칸이 없고 IDE에서 Hook이 도는지 확인되지 않음). 끝까지 지킬 것: Run Recorder, Evidence Binder, Evidence에서 Contract로의 Stale, `tracemark verify`. 6주 차 최소 시연: Claude Code 하나로 3-tank를 세 세션에 걸쳐 만들며 Unbacked, Stale, verify 실패와 통과를 보인다.

첫 마일스톤(2주 차 끝)

- Goal: Claude Code로 3-tank를 만드는 동안 Evidence가 실제 실행과 묶인다
- 범위 밖: Stale 전파, 커밋 결속, CI, Codex
- Done when
  1. 대화 기록의 Bash와 PowerShell 호출을 `tool_use_id`로 `runs.jsonl`과 맞대어 누락 0(성공과 실패 모두, 취소한 호출은 뺌)
  2. 재생한 Evidence 제출 20건 가운데 인용한 10건은 그대로, 인용 없는 10건에는 모두 "Unbacked" note
  3. 실패한 실행을 인용하며 `통과`라 쓴 5건에 모두 불일치 note
  4. simple ledger 파일의 git diff 0, 새 사건의 author가 모두 adapter
- 시연: 5분 화면 녹화(실패한 시험의 Run record, X-ID 전달, Unbacked note)
- Stop when: 1주 첫날 `Exit code N`을 얻지 못하면 종료 코드 대조를 "실행 있음과 없음"의 대조로 줄인다
