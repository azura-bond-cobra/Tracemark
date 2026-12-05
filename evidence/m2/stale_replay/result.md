# Stale 전파 재생

- 시각: 2026-12-05T18:28:27+09:00
- Tracemark 커밋: c4bd01a08ffcc1c0c1acea64341e10ed35e70d15
- 실제 simple ledger 서버, `tracemark install`을 한 새 프로젝트, 실제로 돌린 시험

| 확인 | 결과 |
| --- | --- |
| commit_after_check_is_fresh | 통과 |
| edit_makes_evidence_and_contract_stale | 통과 |
| stale_noted_once_each | 통과 |
| new_evidence_clears_contract | 통과 |
| ledger_check | 통과 |

## 라운드 1: tank.py 고침, X-01 통과, 커밋, C-01과 E-01 기록


## 프롬프트 2: 대조

- context:

```
[Tracemark] Evidence E-01 : 인용한 실행 기록과 맞음
```

- E-01:

```
fresh
```


## 프롬프트 3: 시험 없이 tank.py를 다시 고친 뒤

- context:

```
[Tracemark] Stale 새로 생김 (Ledger에 note로 남김):
- E-01 Stale: 기준 실행 X-01 뒤로 내용이 바뀜 (tank.py 바뀜)
- C-01 Evidence 다시 필요: E-01의 tank.py가 그 실행 뒤에 바뀜
바뀐 파일의 시험을 다시 돌려 새 X-ID를 인용하고 그 Contract를 links에 둔 Evidence를 남김
```

- E-01:

```
stale
```

- C-01_needs:

```
[{"evidence": "E-01", "paths": ["tank.py"]}]
```

- brief:

```
[Tracemark] Stale: Evidence가 기댄 파일의 내용이 그 실행 뒤에 바뀜
- E-01 (X-01 기준): tank.py 바뀜
- C-01 [열림] Evidence 다시 필요: E-01의 tank.py
바뀐 파일의 시험을 다시 돌려 새 X-ID를 인용하고 그 Contract를 links에 둔 Evidence를 남김
```


## 프롬프트 4: X-02 통과를 인용한 E-02 뒤

- context:

```
[Tracemark] Evidence E-02 : 인용한 실행 기록과 맞음
```

- E-01:

```
stale
```

- E-01_superseded_by:

```
["E-02"]
```

- E-02:

```
fresh
```

## Tracemark note

- C-01: [Tracemark] Evidence 다시 필요: E-01의 tank.py가 그 실행 뒤에 바뀜
- E-01: [Tracemark] Stale: 기준 실행 X-01 뒤로 내용이 바뀜 (tank.py 바뀜)
