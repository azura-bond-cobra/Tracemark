# tracemark verify 재생

- 시각: 2026-12-05T21:31:54+09:00
- Tracemark 커밋: 42842499e621f554c5b70cb89f79a541d113e310
- 실제 simple ledger 서버, `tracemark install`을 한 새 프로젝트, 실제로 돌린 시험. 단계마다 `python -m tracemark verify <프로젝트> --json verify_N.json`을 CI처럼 따로 돌림

| 단계 | 한 일 | 기대 | 종료 코드 | 맞음 |
| --- | --- | --- | --- | --- |
| 1 | tank.py를 고치고 X-01 통과, 커밋, E-01 기록을 커밋 | 통과 | 0 | O |
| 2 | 시험 없이 tank.py를 다시 고쳐 커밋 | 실패 | 1 | O |
| 3 | X-02 통과를 인용한 E-02 기록을 커밋 | 통과 | 0 | O |
| 4 | `git commit --no-verify`로 메모(NOTES.md, 검사 대상 아님)를 커밋 | 실패 | 1 | O |

## 1. tank.py를 고치고 X-01 통과, 커밋, E-01 기록을 커밋

```
tracemark verify d2e76ce714c9 (base 3882055c72fe): 커밋 3개, 바뀐 파일 1개, Evidence 1건, 실행 기록 1건
통과  tank.py: E-01
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore
결과: 통과
```

## 2. 시험 없이 tank.py를 다시 고쳐 커밋

```
tracemark verify 3c29956fd2ae (base 3882055c72fe): 커밋 4개, 바뀐 파일 1개, Evidence 1건, 실행 기록 1건
실패  tank.py: E-01 Stale (tank.py 바뀜)
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore
결과: 실패
```

## 3. X-02 통과를 인용한 E-02 기록을 커밋

```
tracemark verify bcf88a1833e3 (base 3882055c72fe): 커밋 5개, 바뀐 파일 1개, Evidence 2건, 실행 기록 2건
통과  tank.py: E-02
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore
결과: 통과
```

## 4. `git commit --no-verify`로 메모(NOTES.md, 검사 대상 아님)를 커밋

```
tracemark verify 376d6331bb0b (base 3882055c72fe): 커밋 6개, 바뀐 파일 1개, Evidence 2건, 실행 기록 2건
실패  trailer 없음: 376d6331bb0b note without hooks
통과  tank.py: E-02
건너뜀  Ledger, Tracemark, Hook 설정 폴더의 파일 23개
건너뜀  .gitignore, NOTES.md
결과: 실패
```

## 커밋과 trailer

```
3882055 3-tank step and test

d652cc5 simple ledger and Tracemark
Ledger-Refs: none

73422ca smaller step
Ledger-Refs: none

d2e76ce ledger: C-01, E-01
Ledger-Refs: none

3c29956 smaller k
Ledger-Refs: C-01, E-01

bcf88a1 ledger: E-02
Ledger-Refs: none

376d633 note without hooks
```
