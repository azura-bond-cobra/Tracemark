# Stop Hook 지문과 Commit Binder

`python scenario/stop_probe.py`의 출력이다(git version 2.38.0.windows.1). simple ledger의 `git_snapshot()`을 라운드 앞뒤로 불러 견준다. '바뀜'이면 블록 없는 답에 Stop Hook이 기록을 되묻는다.

| 경우 | 라운드 앞뒤 지문 | 끝난 뒤 작업 트리 | HEAD에 committed/runs.jsonl |
| --- | --- | --- | --- |
| Tracemark 없음: 고치고 커밋 | 바뀜 | 깨끗 | 아니오 |
| Tracemark 없음: 앞 라운드의 작업을 커밋만 | 바뀜 | 깨끗 | 아니오 |
| Tracemark: 셸 실행만 | 같음 | 깨끗 | 아니오 |
| Tracemark: 고치고 커밋 | 바뀜 | 깨끗 | 예 |
| Tracemark: 그다음 라운드, 셸 실행만 | 같음 | 깨끗 | 예 |
| Tracemark: 앞 라운드의 작업을 커밋만 | 바뀜 | 깨끗 | 예 |
| Tracemark: 경로를 지정한 커밋 (git commit app.py) | 바뀜 | 깨끗 | 예 |
| Tracemark: 그다음 라운드, 셸 실행만 | 같음 | 깨끗 | 예 |
