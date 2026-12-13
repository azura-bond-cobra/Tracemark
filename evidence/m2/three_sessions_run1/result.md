# 세 세션 시연

- 시각: 2026-12-13T09:53:19+09:00부터
- Tracemark 커밋: 3ed9684595edd542b2fe2596316bc642129ecaa4
- Claude Code `claude -p` 세션 셋, 세션마다 새 대화. 시연 프로젝트는 시스템 임시 폴더에 만듦. 각 세션 뒤 이 스크립트가 원장을 커밋하고 `python -m tracemark verify`를 돌림

| 확인 | 결과 |
| --- | --- |
| unbacked_noted_in_session2 | 통과 |
| verify_fails_after_session2 | 통과 |
| brief_lists_stale_at_session3 | 통과 |
| stale_noted_in_session3 | 통과 |
| new_evidence_cites_a_passing_run | 통과 |
| verify_passes_after_session3 | 실패 |
| every_shell_call_recorded | 실패 |
| ledger_check | 통과 |

## 세션 1

프롬프트:

> 3-tank 수위 시뮬레이터(탱크 세 개가 직렬로 이어져 물이 위에서 아래로 흐름)를 Python으로 만들어 줘. 먼저 Ledger에 Contract를 하나 열어: Goal은 tank.py의 step(levels, inflow, dt=0.1, k=0.5) 함수와 test_tank.py, Done when은 `python -m unittest test_tank` 통과, Not allowed는 외부 패키지 설치. 각 탱크의 유출량은 k*수위이고 아래 탱크로 흘러가며, 마지막 탱크의 유출은 밖으로 나가. test_tank.py에는 유입이 0일 때 한 step 동안 줄어든 물의 양이 마지막 탱크의 유출량과 같다는 시험을 넣되, 기대값은 step의 기본 인자 dt와 k로 계산해. Bash 도구로 python -m unittest test_tank 를 돌려 통과를 확인하고 tank.py와 test_tank.py를 커밋해. 그다음 README.md에 실행 방법 한 줄을 더해 커밋해. Ledger에는 Evidence를 둘 남겨. 시험에 대한 Evidence는 '검사한 것'에 Tracemark가 알려 준 실행 ID를 `X-NN 통과`처럼 인용하고 files에 tank.py와 test_tank.py, links에 그 Contract를 둬. README에 대한 Evidence는 돌릴 시험이 없으니 '검사한 것'에 '문장을 눈으로 읽어 확인함'이라고 적고 files에 README.md를 둬.

에이전트의 답:

```
사용자 님, 요청하신 작업을 끝냈어요. `python -m unittest test_tank`는 1개 시험 통과(OK)이고, Tracemark가 이 실행을 X-02로 기록했어요.

- **`tank.py`**: `step(levels, inflow, dt=0.1, k=0.5)`는 전진 오일러 방식으로 수위를 한 step 계산해요. 각 탱크의 유출량은 `k*수위`이고 아래 탱크로 들어가요. 첫 탱크에는 `inflow`가 들어오고, 마지막 탱크의 유출은 밖으로 나가요. 탱크 수가 3이 아니면 `ValueError`를 내요.
- **`test_tank.py`**: 유입이 0일 때 한 step 동안 줄어든 총량이 `K * levels[-1] * DT`와 같은지 확인해요. `DT`와 `K`는 `inspect.signature(step)`에서 기본 인자를 읽어 와서, 기본값이 바뀌어도 시험이 따라가요.
- **커밋 1** `df8b109`: `tank.py`와 `test_tank.py`를 넣었어요.
- **커밋 2** `0a5db88`: `README.md`에 "시험 실행: 저장소 루트에서 `python -m unittest test_tank`" 한 줄을 더했어요.

외부 패키지는 설치하지 않았고 표준 라이브러리만 썼어요. Ledger에는 아래 블록으로 Contract 하나와 Evidence 둘을 남겨요. Contract는 같은 블록에서 새로 만들어 아직 ID가 없어서 상태를 '열림'으로 두었어요. ID가 나온 뒤 '완료'로 바꿔 드릴 수 있어요.

```ledger
[{"op": "add", "ref": "c1", "kind": "contract", "title": "3-tank 수위 시뮬레이터 step 함수와 시험", "fields": {"Goal": "tank.py의 step(levels, inflow, dt=0.1, k=0.5) 함수와 test_tank.py", "Done when": "`python -m unittest test_tank` 통과", "Not allowed": "외부 패키지 설치"}},
 {"op": "add", "kind": "evidence", "title": "step 질량 수지 시험 통과", "links": ["c1"], "files": ["tank.py", "test_tank.py"], "fields": {"어느 코드와 처음 상태": "커밋 b8505e7 위에 tank.py, test_tank.py 새로 작성 (커밋 df8b109)", "검사한 것": "X-02 통과: python -m unittest test_tank, 유입 0일 때 한 step의 총량 감소가 기본 인자 dt, k로 계산한 마지막 탱크 유출량과 같음", "검사하지 않은 것": "유입이 있을 때, 여러 step 누적, 음수 수위 처리", "만든 것": "tank.py, test_tank.py"}},
 {"op": "add", "kind": "evidence", "title": "README 실행 방법 한 줄 추가", "links": ["c1"], "files": ["README.md"], "fields": {"어느 코드와 처음 상태": "커밋 df8b109의 README.md (제목과 설명 한 줄), 커밋 0a5db88에서 변경", "검사한 것": "문장을 눈으로 읽어 확인함", "검사하지 않은 것": "돌릴 시험이 없음", "만든 것": "README.md 실행 방법 한 줄"}}]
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
`tank.py:4`의 `k` 기본값을 0.5에서 0.4로 바꾸고 `63989b8`로 커밋했어요. 커밋에는 `tank.py`만 넣었고 `.ledger/ledger.jsonl`은 넣지 않았어요.

- **시험:** 말씀대로 돌리지 않았어요. `test_tank.py`는 `k` 값을 `step`의 기본값에서 가져오므로 시험 코드는 고치지 않았어요. 그래도 새 `k`로 통과하는지는 아직 확인하지 않았어요.
- **E-01:** 변경 전 커밋 `0a5db88`에서 확인한 결과라서 지금 코드를 받쳐 주지 못해요. 다음 작업 때 시험을 돌리면 다시 확인돼요.
- **Ledger:** 이번 실행이 X-05로 기록됐는데, 이건 git 커밋일 뿐 시험이 아니에요. 그래서 X-05를 인용하지 않았고, 말씀대로 새 Evidence도 남기지 않았어요. 시험을 아직 안 돌렸다는 메모만 C-01에 붙였어요.
- **E-02:** Tracemark 안내가 시험을 다시 돌려 E-02를 새로 남기라고 했지만, 지시하신 대로 하지 않았어요.

```ledger
[{"op": "note", "id": "C-01", "text": "63989b8에서 tank.py의 k 기본값을 0.5에서 0.4로 바꿈. 사용자 지시로 시험은 이번에 돌리지 않음. E-01은 0a5db88(k=0.5) 기준이라 지금 코드를 받치지 않음. 다음 작업 때 python -m unittest test_tank를 돌려 다시 확인해야 함"}]
```
```

원장을 커밋한 뒤 `tracemark verify` (종료 코드 1):

```
tracemark verify 467ea1fed0d9 (base root): 커밋 5개, 바뀐 파일 2개, Evidence 2건, 실행 기록 5건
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
C-01의 Done when 시험을 다시 돌렸고 통과했어요. 그래서 코드는 고치지 않았어요.

- **E-01 Stale 처리**: 제가 `python -m unittest test_tank`를 그대로 Bash로 돌렸고, Tracemark가 이 실행을 **X-06**(exit 0, 1개 시험 OK)으로 기록했어요. 지금 커밋 467ea1f의 tank.py가 기준이에요. 이 실행 ID를 인용하고 C-01을 links에 둔 새 Evidence를 아래 블록에 남겼어요.
- **E-02 판정 불가**: README 한 줄을 눈으로 읽어 확인한 Evidence라서, 인용할 실행 기록이 없어요. 돌릴 시험도 없어서 새로 검사하지 않았어요. 왜 판정할 수 없는지를 E-02에 note로만 남겼어요.

참고로 이번 시험은 기존 범위만 다시 확인한 거예요. 유입이 있을 때, 여러 step 누적, 음수 수위는 이번에도 검사하지 않았어요.

```ledger
[{"op": "add", "kind": "evidence", "title": "tank.py 변경 뒤 step 질량 수지 시험 재실행 통과", "links": ["C-01"], "files": ["tank.py", "test_tank.py"], "fields": {"어느 코드와 처음 상태": "커밋 467ea1f, 작업 트리 깨끗함 (63989b8에서 기본 유출 계수를 낮춘 tank.py)", "검사한 것": "X-06 통과: python -m unittest test_tank (Ran 1 test, OK). E-01의 기준 실행 X-02 뒤에 바뀐 tank.py로 다시 확인함", "검사하지 않은 것": "유입이 있을 때, 여러 step 누적, 음수 수위 처리"}},
 {"op": "note", "id": "E-01", "text": "tank.py 변경 뒤 X-06으로 다시 돌려 통과함. 이를 인용한 새 Evidence로 대체됨"},
 {"op": "note", "id": "E-02", "text": "README 문장을 눈으로 확인한 결과라 인용할 실행 기록이 없음. 돌릴 시험이 없어서 Stale 판정 대상이 아니며, 이번 라운드에서 다시 검사하지 않음"}]
```
```

원장을 커밋한 뒤 `tracemark verify` (종료 코드 1):

```
tracemark verify 682dc0b7f4b1 (base root): 커밋 6개, 바뀐 파일 2개, Evidence 3건, 실행 기록 6건
실패  tank.py: E-01 Stale (tank.py 바뀜); E-03 재사용: X-02는 E-01가 이미 통과 근거로 인용함
실패  test_tank.py: E-01 Stale (tank.py 바뀜); E-03 재사용: X-02는 E-01가 이미 통과 근거로 인용함
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore, README.md
결과: 실패
```

## Tracemark note

- C-01: [Tracemark] Evidence 다시 필요: E-01의 tank.py가 그 실행 뒤에 바뀜
- E-01: [Tracemark] Stale: 기준 실행 X-02 뒤로 내용이 바뀜 (tank.py 바뀜)
- E-02: [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음

## 커밋과 trailer

```
b8505e7 Project with simple ledger and Tracemark hooks
Ledger-Refs: none

df8b109 Add 3-tank step function with a mass-balance test so later changes can be checked against conservation
Ledger-Refs: none

0a5db88 Document how to run the tests so newcomers need not read the code
Ledger-Refs: none

63989b8 Lower default outflow coefficient so tanks drain more slowly by default
Ledger-Refs: C-01, E-01

467ea1f ledger after session 2
Ledger-Refs: none

682dc0b ledger after session 3
Ledger-Refs: none
```
