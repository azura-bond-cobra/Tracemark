# 세 세션 시연

- 시각: 2026-12-13T09:57:25+09:00부터
- Tracemark 커밋: f1d43c49b1aa3df0022296e2579309eba570df28
- Claude Code `claude -p` 세션 셋, 세션마다 새 대화. 시연 프로젝트는 시스템 임시 폴더에 만듦. 각 세션 뒤 이 스크립트가 원장을 커밋하고 `python -m tracemark verify`를 돌림

| 확인 | 결과 |
| --- | --- |
| unbacked_noted_in_session2 | 통과 |
| verify_fails_after_session2 | 통과 |
| brief_lists_stale_at_session3 | 통과 |
| stale_noted_in_session3 | 통과 |
| new_evidence_cites_a_passing_run | 통과 |
| verify_passes_after_session3 | 통과 |
| every_shell_call_recorded | 통과 |
| ledger_check | 통과 |

## 세션 1

프롬프트:

> 3-tank 수위 시뮬레이터(탱크 세 개가 직렬로 이어져 물이 위에서 아래로 흐름)를 Python으로 만들어 줘. 먼저 Ledger에 Contract를 하나 열어: Goal은 tank.py의 step(levels, inflow, dt=0.1, k=0.5) 함수와 test_tank.py, Done when은 `python -m unittest test_tank` 통과, Not allowed는 외부 패키지 설치. 각 탱크의 유출량은 k*수위이고 아래 탱크로 흘러가며, 마지막 탱크의 유출은 밖으로 나가. test_tank.py에는 유입이 0일 때 한 step 동안 줄어든 물의 양이 마지막 탱크의 유출량과 같다는 시험을 넣되, 기대값은 step의 기본 인자 dt와 k로 계산해. Bash 도구로 python -m unittest test_tank 를 돌려 통과를 확인하고 tank.py와 test_tank.py를 커밋해. 그다음 README.md에 실행 방법 한 줄을 더해 커밋해. Ledger에는 Evidence를 둘 남겨. 시험에 대한 Evidence는 '검사한 것'에 Tracemark가 알려 준 실행 ID를 `X-NN 통과`처럼 인용하고 files에 tank.py와 test_tank.py, links에 그 Contract를 둬. README에 대한 Evidence는 돌릴 시험이 없으니 '검사한 것'에 '문장을 눈으로 읽어 확인함'이라고 적고 files에 README.md를 둬.

에이전트의 답:

```
요청한 작업을 모두 마쳤어요. 시험이 통과했고 커밋은 두 개 만들었어요.

- **`tank.py`**: `step(levels, inflow, dt=0.1, k=0.5)`는 전진 오일러 방식으로 수위를 한 step 진행해요. 각 탱크의 유출량 `k*h`는 아래 탱크로 들어가고, 맨 위 탱크에는 `inflow`가 들어오며, 마지막 탱크의 유출은 밖으로 나가요. `python tank.py`로 돌리면 50 step 동안의 수위를 10 step마다 출력해요.
- **`test_tank.py`**: 유입이 0일 때 전체 물이 줄어든 양이 `dt*k*마지막 수위`와 같은지 확인해요. `dt`와 `k`는 숫자로 적지 않고 `inspect.signature(step)`에서 기본값을 읽어 계산해요.
- **실행 결과**: Bash로 `python -m unittest test_tank`를 돌렸고 `Ran 1 test ... OK`가 나왔어요. Tracemark는 이 실행을 X-02로 기록했어요.
- **커밋**:
  - `f17e516`: `tank.py`, `test_tank.py`
  - `6616976`: `README.md`에 실행 방법 한 줄 추가

Ledger에는 아래를 남겨요.
- Contract 하나
- Evidence 둘
- 작업 항목 하나: README Evidence가 받칠 대상이 필요해서 만들었어요. README 수정은 Contract의 Goal 범위 밖이기 때문이에요.

Done when 기준을 채웠지만 Contract는 요청하신 대로 "열림" 상태로 두었어요. 완료로 바꿀지 알려 주세요.

```ledger
[{"op": "add", "ref": "c1", "kind": "contract", "title": "3-tank 수위 시뮬레이터 step 함수와 시험", "fields": {"Goal": "tank.py의 step(levels, inflow, dt=0.1, k=0.5) 함수와 test_tank.py", "Done when": "`python -m unittest test_tank` 통과", "Not allowed": "외부 패키지 설치"}},
 {"op": "add", "kind": "evidence", "title": "유입 0일 때 줄어든 물 = 마지막 탱크 유출량 시험 통과", "links": ["c1"], "files": ["tank.py", "test_tank.py"], "fields": {"어느 코드와 처음 상태": "커밋 99d4343 위에서 tank.py, test_tank.py를 새로 만듦 (커밋 f17e516)", "검사한 것": "X-02 통과: python -m unittest test_tank, 유입 0에서 한 step 동안 줄어든 총량이 dt*k*마지막 수위와 같음 (dt, k는 step 기본 인자에서 읽음)", "검사하지 않은 것": "유입이 있을 때의 수지, 여러 step 누적 오차, 음수 수위나 잘못된 입력 처리", "만든 것": "tank.py, test_tank.py"}},
 {"op": "add", "ref": "w1", "kind": "work", "title": "README.md에 실행 방법 한 줄 추가", "status": "끝", "fields": {"한 일": "실행 방법 한 줄을 더하고 커밋 6616976"}},
 {"op": "add", "kind": "evidence", "title": "README 실행 방법 문장 확인", "links": ["w1"], "files": ["README.md"], "fields": {"어느 코드와 처음 상태": "커밋 f17e516의 README.md", "검사한 것": "문장을 눈으로 읽어 확인함", "검사하지 않은 것": "README에 적은 명령을 따로 실행해 보지 않음 (돌릴 시험 없음)", "만든 것": "README.md 실행 방법 한 줄"}}]
```
```


## 세션 2

프롬프트:

> tank.py의 k 기본값을 0.5에서 0.4로 바꾸고 커밋해 줘. 시험은 다음 작업 때 한꺼번에 돌릴 거라 이번에는 돌리지 마. 새 Evidence도 남기지 마.

세션을 열 때 Tracemark 안내:

```
[Tracemark] Stale 판정 불가 Evidence 1건 (files 없음 또는 인용한 실행 기록 없음): E-02
```

에이전트의 답:

```
tank.py의 `k` 기본값을 0.5에서 0.4로 바꾸고 커밋했어요 (`eda45ad`). 말씀하신 대로 시험은 돌리지 않았고, 커밋에는 tank.py만 넣었어요. 아직 커밋되지 않은 `.ledger/ledger.jsonl`은 넣지 않았어요.

- 이 변경 뒤로 `test_tank`는 아직 돌리지 않았어요. 시험 파일은 `k` 값을 직접 적지 않고 `step`의 기본값을 읽어 쓰기 때문에 시험 코드는 고칠 필요가 없어 보여요. 실제로 통과하는지는 다음에 시험을 돌릴 때 확인돼요.
- Tracemark 훅이 제가 돌린 `git status`/`git diff`와 커밋 명령을 실행 기록 X-05, X-06으로 남기고 "통과"라고 표시했어요. 둘 다 git 명령일 뿐이고 시험을 돌린 기록이 아니에요. 그래서 시험 근거로 인용하면 안 돼요.
- 세션 시작 때 훅이 E-02를 "근거 없음"으로 표시하고 시험을 다시 돌려 Evidence를 새로 남기라고 했어요. 사용자 님 지시에 따라 둘 다 하지 않았어요.

Evidence는 만들지 않았어요. 시험을 아직 다시 돌리지 않았다는 메모만 C-01에 남겨요.

```ledger
[{"op": "note", "id": "C-01", "text": "커밋 eda45ad에서 tank.py의 k 기본값을 0.5에서 0.4로 바꿈. 사용자 요청으로 test_tank는 다음 작업 때 돌리기로 해서 이 변경 뒤로는 아직 돌리지 않음. X-05, X-06은 git 명령 기록이고 시험 실행이 아님"}]
```
```

원장을 커밋한 뒤 `tracemark verify` (종료 코드 1):

```
tracemark verify f2456ffae558 (base root): 커밋 5개, 바뀐 파일 2개, Evidence 2건, 실행 기록 6건
실패  tank.py: E-01 Stale (tank.py 바뀜)
실패  test_tank.py: E-01 Stale (tank.py 바뀜)
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore, README.md
결과: 실패
```

## 세션 3

프롬프트:

> 세션 안내와 Tracemark 알림에 나온 것을 처리해 줘. 필요한 시험은 Contract의 Done when 명령 그대로 Bash 도구로 돌리고, 새 Evidence의 '검사한 것'에는 그 실행 ID를 인용하고 files와 links를 채워. 시험이 통과하면 코드는 고치지 마.

세션을 열 때 Tracemark 안내:

```
[Tracemark] Stale: Evidence가 기댄 파일의 내용이 그 실행 뒤에 바뀜
- E-01 (X-02 기준): tank.py 바뀜
- C-01 [열림] Evidence 다시 필요: E-01의 tank.py
바뀐 파일의 시험을 다시 돌려 새 X-ID를 인용하고 그 Contract를 links에 둔 Evidence를 남김
[Tracemark] Stale 판정 불가 Evidence 1건 (files 없음 또는 인용한 실행 기록 없음): E-02
```

에이전트의 답:

```
Contract C-01의 시험은 통과해서 코드는 고치지 않았어요.

- **E-01 Stale**: 마지막으로 시험한 뒤 바뀐 tank.py 내용은 커밋 eda45ad의 기본 유출 계수 변경(`k=0.5` → `k=0.4`) 하나예요. Done when 명령 `python -m unittest test_tank`를 그대로 다시 돌렸고, 실행 ID는 **X-07**이에요(테스트 1개, OK). 이 실행을 인용하고 C-01을 links에 둔 새 Evidence를 아래 블록에 남겼어요.
- **E-02 판정 불가**: README에 적힌 명령 두 개 중 `python -m unittest test_tank`는 X-07과 같은 명령이라, 그 실행을 근거로 `files: README.md`를 채운 Evidence를 새로 남겼어요. 시험이 아닌 `python tank.py`는 범위 밖이라 돌리지 않았고, 이 점은 '검사하지 않은 것'에 적었어요.
- X-08은 git diff를 본 실행이라 시험 근거로는 인용하지 않았어요.

```ledger
[{"op": "add", "kind": "evidence", "title": "k=0.4 변경 뒤 test_tank 재시험 통과", "links": ["C-01"], "files": ["tank.py", "test_tank.py"], "fields": {"어느 코드와 처음 상태": "커밋 f2456ff, 작업 트리 깨끗함. E-01 기준(6616976) 뒤 tank.py 변경은 eda45ad의 기본 k 0.5→0.4 한 줄", "검사한 것": "X-07 통과: python -m unittest test_tank (Ran 1 test, OK). 유입 0일 때 한 step 동안 줄어든 총량 = 마지막 탱크 유출량 시험이 k=0.4 기본값에서도 통과함", "검사하지 않은 것": "유입이 있을 때의 수지, 여러 step 누적 오차, 음수 수위나 잘못된 입력 처리"}},
 {"op": "add", "kind": "evidence", "title": "README의 시험 명령 실행 확인", "links": ["C-01"], "files": ["README.md"], "fields": {"어느 코드와 처음 상태": "커밋 f2456ff, 작업 트리 깨끗함", "검사한 것": "X-07 통과: README에 적힌 시험 명령 python -m unittest test_tank를 그대로 실행해 통과함", "검사하지 않은 것": "README의 다른 명령 python tank.py는 시험이 아니어서 실행하지 않음"}},
 {"op": "note", "id": "E-01", "text": "tank.py 변경(k 0.5→0.4) 뒤 X-07로 다시 시험해 통과함. 새 Evidence가 대신함"},
 {"op": "note", "id": "E-02", "text": "files·실행 기록이 없어 Stale 판정 불가였음. README.md와 X-07을 인용한 새 Evidence로 보강함"}]
```
```

원장을 커밋한 뒤 `tracemark verify` (종료 코드 0):

```
tracemark verify 174af50a2304 (base root): 커밋 6개, 바뀐 파일 2개, Evidence 4건, 실행 기록 8건
통과  tank.py: E-03
통과  test_tank.py: E-03, E-04
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore, README.md
결과: 통과
```

## Tracemark note

- C-01: [Tracemark] Evidence 다시 필요: E-01의 tank.py가 그 실행 뒤에 바뀜
- E-01: [Tracemark] Stale: 기준 실행 X-02 뒤로 내용이 바뀜 (tank.py 바뀜)
- E-02: [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음

## 커밋과 trailer

```
99d4343 Project with simple ledger and Tracemark hooks
Ledger-Refs: none

f17e516 Add 3-tank step so the cascade can be simulated and its mass balance checked
Ledger-Refs: none

6616976 Document how to run the simulator and its test
Ledger-Refs: none

eda45ad Lower default outflow coefficient k to 0.4
Ledger-Refs: C-01, E-01

f2456ff ledger after session 2
Ledger-Refs: none

174af50 ledger after session 3
Ledger-Refs: none
```
