# 실행 ID 재사용과 등록 시험 명령 대조 재생

- 시각: 2026-12-13T10:00:10+09:00
- Tracemark 커밋: f1d43c49b1aa3df0022296e2579309eba570df28
- 실제 simple ledger 서버, `tracemark install`을 한 새 프로젝트, 실제로 돌린 명령

| 확인 | 결과 |
| --- | --- |
| entries_carry_their_round | 통과 |
| same_round_may_share_a_run | 통과 |
| reuse_noted | 통과 |
| unregistered_command_noted | 통과 |
| registered_command_backed | 통과 |
| ledger_check | 통과 |

| Evidence | 라운드 | 검사한 것 | Tracemark note |
| --- | --- | --- | --- |
| E-01 | R-01 | python -m unittest -q test_tank 실행 결과 X-01 통과 | - |
| E-02 | R-01 | 같은 실행 X-01 통과로 확인 | - |
| E-03 | R-02 | X-01 통과 | [Tracemark] 재사용: X-01는 E-01가 이미 통과 근거로 인용함 |
| E-04 | R-02 | X-02 통과 | [Tracemark] 등록 시험 명령 아님: 통과로 인용한 X-02(`python --version`)가 C-01 `python -m unittest test_tank`의 Done when 명령을 돌리지 않음 |
| E-05 | R-02 | python -m unittest -q test_tank 실행 결과 X-03 통과 | - |

## 라운드 1: C-01 등록(Done when `python -m unittest test_tank` 통과), X-01 통과, E-01과 E-02가 함께 X-01 인용

## 프롬프트 2: 대조

```
[Tracemark] Evidence E-01, E-02 : 인용한 실행 기록과 맞음
```

## 라운드 2: E-03이 X-01를 다시 인용, `python --version`(X-02)를 인용한 E-04, X-03 통과를 인용한 E-05

## 프롬프트 3: 대조

```
[Tracemark] Evidence 대조 결과 (Ledger에 note로 남김):
- E-03 재사용: X-01는 E-01가 이미 통과 근거로 인용함
- E-04 등록 시험 명령 아님: 통과로 인용한 X-02(`python --version`)가 C-01 `python -m unittest test_tank`의 Done when 명령을 돌리지 않음
근거 없는 Evidence는 Contract의 Done when 시험을 다시 돌려 새 X-ID를 인용한 Evidence로 새로 남김
[Tracemark] Evidence E-05 : 인용한 실행 기록과 맞음
```
