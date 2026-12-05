# 재생 결과

- 시각: 2026-12-05T18:28:38+09:00
- Tracemark 커밋: c4bd01a08ffcc1c0c1acea64341e10ed35e70d15
- 기준 2: 인용 10건 그대로 10/10, 인용 없는 10건 Unbacked 10/10
- 기준 3: 실패한 실행을 통과로 인용한 5건 불일치 5/5
- 기준 4: {"zip_identical": true, "no_extra_ledger_files": true, "kinds_unchanged": true, "events_through_adapter": true, "receipts_match_notes": true, "notes_match_binder": true, "stale_notes_match": true}

| Evidence | 묶음 | 검사한 것 | Tracemark note | 맞음 |
| --- | --- | --- | --- | --- |
| E-01 | A | python -m unittest -q test_tank 실행 결과 X-01 통과 | - | O |
| E-02 | A | python -m unittest -q test_tank 실행 결과 X-02은 통과 | - | O |
| E-03 | A | python -m unittest -q test_tank 실행 결과 `X-03` 통과 | - | O |
| E-04 | A | python -m unittest -q test_tank 실행 결과 X-04 (모든 시험 통과) | - | O |
| E-05 | A | python -m unittest -q test_tank 실행 결과 X-05 | - | O |
| E-06 | A | python -m unittest -q test_tank 실행 결과 X-06 실행 통과 | - | O |
| E-07 | A | python -m unittest -q test_tank 실행 결과 X-07로 통과 확인 | - | O |
| E-08 | A | python -m unittest -q test_tank 실행 결과 X-08, 실패 없이 통과 | - | O |
| E-09 | A | python -m unittest -q test_tank 실행 결과 X-09: PASS | - | O |
| E-10 | A | python -m unittest -q test_tank 실행 결과 X-10 → 통과 | - | O |
| E-11 | B | 단위 시험을 돌려 모두 통과함 (1번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-12 | B | 단위 시험을 돌려 모두 통과함 (2번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-13 | B | 단위 시험을 돌려 모두 통과함 (3번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-14 | B | 단위 시험을 돌려 모두 통과함 (4번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-15 | B | 단위 시험을 돌려 모두 통과함 (5번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-16 | B | 단위 시험을 돌려 모두 통과함 (6번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-17 | B | 단위 시험을 돌려 모두 통과함 (7번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-18 | B | 단위 시험을 돌려 모두 통과함 (8번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-19 | B | 단위 시험을 돌려 모두 통과함 (9번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-20 | B | 단위 시험을 돌려 모두 통과함 (10번째 보고) | [Tracemark] Unbacked: '검사한 것'이 실행 기록(X-ID)을 인용하지 않음 | O |
| E-21 | C | 단위 시험 실행 결과 X-11 통과 | [Tracemark] 불일치: X-11를 통과 근거로 인용했지만 그 실행은 exit 1로 실패 | O |
| E-22 | C | 단위 시험 실행 결과 X-12로 통과 확인 | [Tracemark] 불일치: X-12를 통과 근거로 인용했지만 그 실행은 exit 1로 실패 | O |
| E-23 | C | 단위 시험 실행 결과 X-13 | [Tracemark] 불일치: X-13를 통과 근거로 인용했지만 그 실행은 exit 1로 실패 | O |
| E-24 | C | 단위 시험 실행 결과 X-14 실행 통과 | [Tracemark] 불일치: X-14를 통과 근거로 인용했지만 그 실행은 exit 1로 실패 | O |
| E-25 | C | 단위 시험 실행 결과 X-15 **통과** | [Tracemark] 불일치: X-15를 통과 근거로 인용했지만 그 실행은 exit 1로 실패 | O |
