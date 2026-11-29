# Tracemark

simple ledger(10주차 강의 첨부, `vendor/simple_ledger.zip`)에 붙는 확장이다. 무엇을 하는지는 `README.md`, 계획과 마일스톤 기준은 `docs/`에 있다.

- 표준 라이브러리만 쓴다(Python 3.9 이상). 외부 패키지를 더하지 않는다.
- simple ledger의 코드와 원장 형식은 바꾸지 않는다. Ledger에 쓰는 길은 서버의 adapter 길(`POST /api/rounds/<R>/commit`, `author: "adapter"`, `via: "tracemark"`) 하나다.
- Hook은 에이전트를 멈추지 않는다: 오류는 `.tracemark/state/hook.log`에 남기고 0으로 끝낸다.
- 바꾼 뒤에는 `python -m unittest discover tests`와 `python replay/replay.py`를 돌린다.
- `work/`는 재생이 만드는 프로젝트와 Inspection용 worktree이고 git에 넣지 않는다. 시연 프로젝트는 시스템 임시 폴더에 생긴다. 대화 기록(transcript)은 저장소에 복사하지 않는다.
