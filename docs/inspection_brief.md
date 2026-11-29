# Inspection 지시문 (첫 마일스톤)

너는 Tracemark 저장소의 Inspection 담당이다. 코드를 고치지 말고 읽기만 한다. 결과는 리뷰 보고서 하나다.

## 맞대어 읽을 것

- 정한 것(Decisions): `docs/plan.md`(6주 계획과 첫 마일스톤), `docs/milestone1.md`(마일스톤 기준과 고친 문장), `README.md`, `AGENTS.md`
- 만든 것(Artifacts): `tracemark/`(recorder.py, binder.py, hook.py, cli.py, common.py), `replay/replay.py`, `scenario/run_sessions.py`, `tests/test_tracemark.py`, `evidence/m1/`
- 붙는 대상: `vendor/simple_ledger.zip`(강의 첨부 원본 simple ledger). 필요하면 `python -m zipfile -l`로 목록을 보고, 내용은 압축을 풀지 말고 `python -c`로 zip 안의 파일을 읽어 본다. 특히 `.ledger/API.md`, `.ledger/server.py`, `.ledger/hooks.py`, `.ledger/lib.py`
- Claude Code Hook의 입력과 출력은 https://code.claude.com/docs/en/hooks 기준이다. 네트워크가 없으면 문서를 읽지 못한 것으로 적는다.

## 볼 것

1. 마일스톤 기준 1~4가 이 코드와 점검 스크립트로 정말 판정되는가. 판정을 거짓으로 통과시킬 수 있는 구멍(점검 스크립트가 보지 않는 경우, 너무 너그러운 조건)
2. Run Recorder: PostToolUse와 PostToolUseFailure의 입력 해석(성공, `Exit code N`, 중단, 셸 미시작), 병렬 호출의 X-ID 충돌, 같은 호출의 중복 기록, 비밀 가림의 빈틈, 바뀐 파일 해시
3. Evidence Binder: 인용 해석의 오판(놓침과 잘못 잡음), simple ledger의 UserPromptSubmit Hook과 병렬로 돌 때의 경합, 라운드를 못 찾을 때, 서버가 꺼져 있을 때, 같은 Evidence를 두 번 대조하거나 영영 대조하지 않는 경우
4. simple ledger를 바꾸지 않는다는 원칙과 adapter 길의 사용이 API.md와 맞는가
5. 문서와 코드가 서로 다른 곳

## 보고서 형식 (마크다운, 한국어)

```
# Tracemark 첫 마일스톤 Inspection 보고서

- 대상 커밋: <git rev-parse HEAD>
- 검토자: <모델 이름>
- 읽은 파일: <목록>

## 판정
<마일스톤 기준 1~4 각각: 판정 가능 / 조건부 / 판정 불가, 한 줄 이유>

## 지적
| # | 심각도(높음/중간/낮음) | 위치(파일:줄) | 내용 | 근거 | 제안 |

## 확인하지 못한 것
<읽지 못했거나 실행하지 않아 판단하지 못한 것>
```

지적은 근거(코드 줄, 문서 문장)가 있는 것만 쓴다. 추측은 '확인하지 못한 것'에 둔다. 지적이 없으면 없다고 쓴다.
