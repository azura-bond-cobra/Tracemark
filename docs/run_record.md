# Run record 형식

`<프로젝트>/.tracemark/runs.jsonl`의 한 줄이 셸 호출 하나다. Run Recorder(`tracemark/recorder.py`)만 덧붙인다. 이 파일은 git 밖에 둔다. 커밋할 때 Commit Binder가 그때까지의 기록 전부를 같은 형식으로 `.tracemark/committed/runs.jsonl`에 옮겨 그 커밋에 넣는다(id 순, `docs/milestone2.md` 1절).

| 칸 | 값 |
| --- | --- |
| `id` | `X-01`, `X-02`, ... 한 번 준 번호는 다시 주지 않는다(`state/counter`와 파일의 가장 큰 번호 중 큰 쪽 + 1) |
| `time` | Hook이 돈 시각(ISO 8601, 지역 시간대) |
| `session` | Claude Code의 `session_id` |
| `tool_use_id` | Claude Code의 `tool_use_id`. 같은 값이 이미 있으면 새로 적지 않는다 |
| `tool` | `Bash` 또는 `PowerShell` |
| `event` | `PostToolUse` 또는 `PostToolUseFailure` |
| `command` | 실행한 명령. 비밀 꼴(키, 토큰, 비밀번호, Bearer와 Basic, URL의 사용자:비밀번호)은 `***`, 홈 경로는 `~` |
| `status` | `pass`(exit 0), `fail`(exit N, N ≠ 0), `interrupt`(중단), `background`(백그라운드로 시작만 함), `error`(종료 코드를 얻지 못함) |
| `exit_code` | 정수 또는 null |
| `output_sha256` | 출력(stdout과 stderr, 실패면 `Exit code N` 줄을 뺀 나머지)의 SHA-256 |
| `output_lines` | 출력의 줄 수. 출력 내용은 남기지 않는다 |
| `head` | 그때의 git HEAD |
| `files` | Hook이 돌 때 HEAD와 다른 파일(수정, 추가, 추적되지 않음, 지움)마다 작업 트리 내용의 git blob id. 지운 파일은 null. `.ledger/`, `.tracemark/`, `.claude/`, `.codex/`, `.agents/`는 뺀다 |
| `hash_failed` | (있을 때만) 해시를 얻지 못한 경로 |

`status`가 `pass`인 실행만 Evidence의 통과 근거가 된다. 에이전트는 도구 결과 옆에서 `[Tracemark] 이 실행을 X-03로 기록함 (...)`을 받는다.
