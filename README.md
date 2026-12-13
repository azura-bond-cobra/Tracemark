# Tracemark

Tracemark는 10주차 강의의 simple ledger에 붙는 확장이다. 코딩 에이전트(Claude Code)가 Ledger에 남기는 Evidence를 실제로 실행된 셸 명령의 기록에 묶고, 그 Evidence가 기댄 파일이 바뀌면 낡았다고(Stale) 알리고, 커밋과 Ledger를 서로 잇는다. 마지막에 `tracemark verify`가 커밋 범위의 변경마다 실제 실행에 기댄 Evidence가 있는지 검사한다.

![Ledger 뷰어: Tracemark가 E-04에 남긴 note](docs/images/ledger_viewer.png)

*simple ledger의 뷰어. 에이전트가 쓴 Evidence E-04는 "X-02 통과"를 근거로 들었지만, X-02는 `python --version`이었다. Tracemark가 다음 프롬프트 때 이를 C-01의 Done when 시험 명령과 대조해 note를 남겼다(`replay/week5_replay.py`로 만든 프로젝트).*

## Why

10주차 강의는 Journal(무엇을 했는가)과 Ledger(Decision, Contract, Evidence)를 나누고, Journal에는 Who-Why-Verified가 없다고 한다. simple ledger는 Who와 Why를 남긴다. Verified는 반만 남는다. 빈칸은 셋이다.

1. 자기 신고 Evidence: Evidence의 칸 "검사한 것"은 에이전트가 답 끝에 쓰는 글이다. 서버는 스키마, 필수 칸, 가리킨 ID를 검사하고, 그 검사가 실제로 실행됐는지와 통과했는지는 보지 않는다. 에이전트가 시험을 돌리지 않고 "통과"라고 써도, 실패한 시험을 통과라고 써도 그대로 남는다.
2. 꺼 둔 Stale: simple ledger의 서버는 Stale을 일부러 꺼 두었다(`server.py`의 `STALE = False`). 기록하고 나서 커밋하면 그 라운드의 항목이 모두 걸리기 때문이고, 주석은 무엇이 무엇에 기대는지 따라 퍼뜨리는 Stale 전파가 생기면 다시 잇는다고 한다. 그래서 1일 차의 "통과" Evidence가 그 뒤 코드가 바뀌어도 3일 차까지 그대로 쓰인다.
3. 한 방향 연결: Ledger의 기록에는 그때의 git 커밋이 붙는다(Ledger에서 커밋으로). 커밋에서 Ledger로 가는 길은 없다.

기존 도구로는 풀리지 않는다. git log에는 What만 남는다. CI는 시험 결과를 남기지만 그 결과가 어느 Contract의 Done when을 확인한 것인지 모른다. 에이전트의 메모리 파일은 에이전트마다 따로 있다.

## What

| 구성요소 | 붙는 자리 | 하는 일 |
| --- | --- | --- |
| Run Recorder | Claude Code의 PostToolUse, PostToolUseFailure Hook (matcher `Bash\|PowerShell`) | 셸 호출마다 명령(비밀 가림), 종료 상태, 출력 해시, HEAD, 그 시점에 HEAD와 다른 파일의 git blob 해시(지워진 파일은 null)를 `.tracemark/runs.jsonl`에 덧붙이고, 실행 ID(X-01 …)를 `additionalContext`로 에이전트에게 알린다. 형식은 `docs/run_record.md` |
| Evidence Binder | UserPromptSubmit Hook | 다음 프롬프트 때 Ledger의 새 Evidence를 `runs.jsonl`과 대조한다. 인용한 실행 ID가 없으면 "Unbacked", 실패한 실행을 통과로 인용하면 "불일치", 다른 라운드의 Evidence가 이미 통과 근거로 쓴 실행만 다시 인용하면 "재사용"(이미 쓴 실행은 근거로 세지 않는다), 받치는 Contract의 Done when에 적힌 시험 명령(백틱 안의 `python -m unittest test_tank` 같은 것)을 돌린 실행을 통과로 인용하지 않았으면 "등록 시험 명령 아님" note를 Ledger의 adapter 쓰기 길로 남기고 에이전트에게 알린다 |
| Stale Propagator | SessionStart Hook, Evidence Binder와 같은 UserPromptSubmit Hook | Evidence가 기댄 파일(`files`와 기준 실행이 부른 시험 파일)의 내용이 인용한 실행 때와 지금 다르면 그 Evidence를 Stale로, `links`로 이어진 Contract를 "Evidence 다시 필요"로 판정한다. 커밋이 아니라 내용 해시로 판정하므로 시험한 뒤 커밋해도 Stale이 되지 않는다. 세션 안내에 목록을 넣고, 새로 생긴 Stale은 adapter 길의 note로 한 번 남긴다 |
| Commit Binder | git의 pre-commit, commit-msg, post-commit Hook (`core.hooksPath`가 가리키는 `.githooks/`) | 커밋할 때 그때까지의 실행 기록 전부를 `.tracemark/committed/runs.jsonl`로 커밋에 함께 넣고, 커밋이 바꾼 파일이 속한 Ledger 항목을 `Ledger-Refs: C-01, E-03` trailer로 붙인다. 항목은 파일마다 그 파일을 `files`에 둔 가장 새 Evidence, 그 Evidence가 `links`로 받치는 열린 Contract, 그 파일을 `files`에 둔 열린 Contract다. 어느 항목에도 속하지 않는 커밋에는 `Ledger-Refs: none`을 붙인다. Ledger 서버 없이 `.ledger/ledger.jsonl`을 읽고, 커밋을 막지 않는다 |
| `tracemark verify` | 명령, CI의 한 단계(`docs/ci/tracemark-verify.yml`) | 한 커밋의 원장, 커밋된 실행 기록, 파일 내용만 읽고 두 가지를 본다: 범위의 모든 커밋에 trailer가 있는가, 범위가 바꾼 파일마다 fresh이고 인용이 맞고 통과한 실행에 기댄 Evidence가 있는가. 아니면 종료 코드 1로 실패한다. Tracemark에서 무엇을 막는 곳은 이것 하나다 |
| 사람 | 세션 안내, Ledger 뷰어, verify 출력 | Stale과 note가 붙은 Evidence를 보고 Contract의 Done when을 판단한다. 고칠 것은 에이전트에게 말한다. Ledger에 직접 쓰지 않는 simple ledger의 원칙은 그대로다 |

simple ledger의 코드, `config.json`의 kinds, 원장 형식은 바꾸지 않는다. Tracemark의 기록은 새 파일 `runs.jsonl`, adapter 길의 `note`, 커밋의 trailer로만 들어간다. 표준 라이브러리만 쓴다.

![tracemark verify: 받친 변경은 통과, 시험 없이 고친 커밋과 --no-verify 커밋은 실패](docs/images/verify.png)

*`replay/verify_replay.py`의 네 단계. 2단계는 Evidence E-01이 기댄 `tank.py`를 시험 없이 고쳐 커밋했으므로 Stale로 실패하고, 3단계에서 새 시험을 인용한 E-02를 커밋하자 통과한다. 4단계의 `--no-verify` 커밋은 trailer가 없어 실패한다(출력은 `evidence/m2/verify_replay/result.md`).*

## How

### 데이터 흐름

1. 에이전트가 셸 명령을 실행하면 Run Recorder가 X-ID로 남기고, 도구 결과 옆에 `[Tracemark] 이 실행을 X-03로 기록함 (exit 0, 통과 ...)`으로 알린다.
2. 에이전트가 답 끝 블록에 Evidence를 쓰고 "검사한 것"에 `X-03 통과`처럼 인용한다. simple ledger가 이를 Ledger에 넣는다.
3. 다음 프롬프트 때 Evidence Binder가 Evidence를 실행 기록과 대조하고, Stale Propagator가 Evidence가 기댄 파일을 지금 내용과 견준다. 어긋나면 note를 남기고 에이전트에게 알린다.
4. 세션이 시작되면 세션 안내에 Stale 목록이 들어간다.
5. 커밋하면 Commit Binder가 실행 기록을 커밋에 넣고 trailer를 붙인다.
6. `tracemark verify`가 커밋 범위를 검사한다. 커밋에 든 것만 읽으므로 새 clone(CI)에서도 답이 같다.

### 준비물

- Python 3.9 이상. simple ledger의 Hook은 `python`이라는 이름으로 Python을 부르므로 `python`이 PATH에 있어야 한다.
- git
- Claude Code. simple ledger의 라운드 요약은 기본(`config.json`의 `summarizer.engine`이 `auto`)으로 설치된 `claude`나 `codex` CLI를 부른다. 둘 다 없으면 요약만 꺼진다.
- 외부 패키지는 없다.

### 붙이기

명령은 Tracemark 폴더에서 돌린다. `<프로젝트>`는 붙일 프로젝트의 경로이고, 그 프로젝트는 git 저장소의 맨 위여야 한다.

1. Tracemark를 받는다.

   ```
   git clone https://github.com/azura-bond-cobra/Tracemark.git
   cd Tracemark
   ```

2. 프로젝트에 simple ledger를 붙인다. `vendor/simple_ledger.zip`은 강의 첨부 원본이고, 안에는 `.ledger/` 폴더 하나만 있다. 자세한 것은 zip 안의 `.ledger/SETUP.md`에 있다.

   ```
   python -m zipfile -e vendor/simple_ledger.zip <프로젝트>
   cd <프로젝트>
   python .ledger/setup.py
   cd <Tracemark 폴더>
   ```

3. Tracemark를 붙인다.

   ```
   python -m tracemark install <프로젝트>
   ```

   - `<프로젝트>/.claude/settings.json`에 Claude Code Hook 넷(PostToolUse, PostToolUseFailure, UserPromptSubmit, SessionStart)을 더한다. Hook은 이 명령을 돌린 Python으로 불린다. Ledger의 Hook은 그대로 둔다. 두 Hook을 합친 결과의 예는 `docs/claude-settings.example.json`이다.
   - `.gitignore`에 `.tracemark/*`와 `!.tracemark/committed/`를 더한다. simple ledger의 Stop Hook은 git이 무시하지 않는 파일의 변화를 보고 기록을 되묻는다. 그래서 셸 명령마다 바뀌는 `runs.jsonl`은 git 밖에 두고, 커밋 때만 바뀌는 `committed/runs.jsonl`만 git에 넣는다. 커밋은 HEAD를 바꿔 어차피 Stop Hook의 비교값을 바꾸므로 되묻기가 늘지 않는다(`docs/milestone2.md`).
   - Commit Binder의 git Hook 셋을 `.githooks/`에 쓰고 `core.hooksPath`를 그리로 돌린다. Hook 파일에는 이 PC의 경로가 들어가지 않는다. Python과 Hook 스크립트의 경로는 이 clone의 git 설정(`tracemark.python`, `tracemark.hook`)에만 남는다. `core.hooksPath`가 이미 다른 곳을 가리키거나 `.git/hooks`에 쓰고 있는 Hook이 있으면 git Hook은 설치하지 않고 까닭을 출력한다.

4. 붙인 것을 커밋한다. `tracemark verify`는 `.githooks/commit-msg`를 처음 넣은 커밋부터 검사한다.

   ```
   cd <프로젝트>
   git add .ledger .codex .agents .githooks .gitignore
   git commit -m "simple ledger and Tracemark"
   ```

   `.codex/`와 `.agents/`는 simple ledger의 `setup.py`가 Codex와 Antigravity용으로 쓴 Hook 설정이고 상대 경로만 들어 있다. `.claude/settings.json`에는 이 PC의 Python과 Tracemark 경로가 들어 있다. 공개 저장소라면 이 파일은 커밋하지 않는다.

5. Claude Code를 그 프로젝트에서 다시 띄운다. 폴더 신뢰를 물으면 신뢰한다(simple ledger의 `setup.py`가 출력하는 안내와 같다). Hook은 사람이 신뢰해야 돈다.

프로젝트를 새로 clone했으면 3번을 다시 돌린다. 그 전에는 git Hook이 아무것도 하지 않는다.

### 쓰기

- Contract의 Done when에 시험 명령을 백틱으로 적는다. 예: ``Done when: `python -m unittest test_tank` 통과``. Evidence Binder는 Evidence가 인용한 실행이 이 명령을 돌렸는지 본다.
- 에이전트는 시험을 돌린 뒤 Evidence의 "검사한 것"에 Tracemark가 알려 준 실행 ID를 `X-03 통과`처럼 인용하고, `files`에 확인한 파일을, `links`에 받치는 Contract를 둔다.
- 다음 프롬프트 때 대조 결과가 에이전트의 맥락과 Ledger 뷰어의 note로 온다. Stale 목록은 세션을 열 때 온다.
- 커밋 범위를 검사한다. 실패면 종료 코드 1이다.

  ```
  python -m tracemark verify <프로젝트>
  ```

### Claude Code 없이 해 보기

재생 스크립트는 `work/` 아래에 3-tank 프로젝트를 새로 만들고(git, simple ledger, `tracemark install`), 실제 Ledger 서버를 띄우고, 실제로 명령을 돌려 Tracemark Hook에 넣는다. Claude Code 로그인은 필요 없다(라운드 요약은 끈다). 기본 출력 폴더는 `evidence/` 아래의 기록이므로, 해 볼 때는 `--out`으로 다른 곳을 준다.

```
python replay/verify_replay.py --out work/try/verify
python replay/week5_replay.py --out work/try/week5
python replay/stale_replay.py --out work/try/stale
python -m unittest discover tests
```

출력 폴더의 `result.md`에 단계별 결과가 있다. 실제 Claude Code 세션 셋으로 같은 흐름을 보인 기록은 `evidence/m2/three_sessions/result.md`에 있다. 재생이 만든 프로젝트(`work/replay-…`)에서 `python .ledger/ledger.py up`으로 서버를 띄우면 뷰어에서 note를 볼 수 있다.

### CI

- 붙인 프로젝트의 CI: `docs/ci/tracemark-verify.yml`을 `<프로젝트>/.github/workflows/`에 복사한다. 커밋 범위 전체를 받아(`fetch-depth: 0`) Tracemark를 옆에 받고, `python -m tracemark verify`를 돌린다. 실패면 job이 실패하고, `--json` 결과는 산출물로 남는다. 읽기 전용이고 Ledger 서버와 비밀 값이 필요 없다.
- Tracemark 자신의 CI(`.github/workflows/ci.yml`): Ubuntu와 Windows에서 단위 시험과 재생 셋을 돌린다. 재생은 실제 simple ledger 프로젝트를 만들어 verify가 받친 변경은 통과시키고 시험 없이 고친 커밋과 `--no-verify` 커밋은 실패로 보는지 확인한다. 재생 결과는 산출물로 남는다.

### 명령

```
python -m tracemark install <프로젝트>                    Claude Code Hook과 git Hook 설치
python -m tracemark runs <프로젝트>                       실행 기록 목록
python -m tracemark stale <프로젝트> [--json OUT]          Evidence와 Contract마다 Stale 판정
python -m tracemark verify <프로젝트> [--rev R] [--base B] [--only GLOB] [--skip GLOB] [--json OUT]
                                                          커밋 범위의 trailer와 바뀐 파일의 Evidence 검사 (통과 0, 실패 1, 범위를 정하지 못함 2)
python -m tracemark audit-runs <프로젝트> [--json OUT]     대화 기록의 셸 호출과 runs.jsonl 대조 (누락, 상태 불일치)
python -m tracemark check-ledger <프로젝트> --zip vendor/simple_ledger.zip [--json OUT]
                                                          Ledger 코드가 원본과 같은지, Tracemark 사건이 adapter 길로 들어왔는지
python replay/replay.py [--out D]                         Evidence 제출 25건 재생 (마일스톤 기준 2~4, 기본 출력은 evidence/m1/replay)
python replay/stale_replay.py [--out D]                   Stale 전파 재생 (기본 출력은 evidence/m2/stale_replay)
python replay/verify_replay.py [--out D]                  verify 실패와 통과 재생 (기본 출력은 evidence/m2/verify_replay)
python replay/week5_replay.py [--out D]                   실행 ID 재사용과 등록 시험 명령 재생 (기본 출력은 evidence/m2/week5_replay)
python scenario/run_sessions.py                           3-tank를 Claude Code 세션 넷으로 만드는 시나리오 (기준 1, 4, Claude Code 로그인 필요)
python scenario/three_sessions.py                         세 세션 시연: Unbacked, Stale, verify 실패와 통과 (Claude Code 로그인 필요, 기본 출력은 evidence/m2/three_sessions)
python scenario/stop_probe.py [--out F]                  Commit Binder가 Ledger Stop Hook의 비교값을 새로 바꾸지 않는지
python -m unittest discover tests                         단위 시험
```

`verify`의 범위는 `--base`가 없으면 Commit Binder의 Hook을 처음 넣은 커밋부터다. Markdown, `.gitignore`, `.gitattributes`, LICENSE, Ledger와 Tracemark와 Hook 설정 폴더(`.ledger/`, `.tracemark/`, `.claude/`, `.codex/`, `.agents/`, `.githooks/`, `.github/`)는 건너뛴다.

## Agent와 Harness 설정

이 저장소는 Claude Code로 만들었다. 개발 세션은 사용자의 다른 작업 공간에서 띄웠으므로, 이 저장소의 지시 파일 말고도 사용자 전역 지시, 출력 스타일, 그 작업 공간의 지시와 자동 메모리가 함께 들어갔다. 그 셋은 다른 개인 프로젝트의 이름과 경로를 뺀 사본을 `docs/harness/`에 둔다.

### 개발에 쓴 설정

| 파일 | 쓰임 |
| --- | --- |
| `docs/harness/global-instructions.md` | 사용자 전역 지시(`~/.claude/CLAUDE.md`)의 사본. 답은 한국어 해요체, 파일은 그 장르의 말투, em dash 금지, 작업 공간 밖은 묻고 읽음, 의미 있는 단위로 커밋, 버전과 동작은 공식 문서를 읽고 말함, 산출물은 `out/`과 `scratch/`에 |
| `docs/harness/output-style-ko-direct.md` | Claude Code 출력 스타일 `ko-direct`의 본문. 답의 모양(결론, 근거, 되돌리는 길, 결정 요청)과 검증한 것과 하지 않은 것을 가르는 규칙. 다른 프로젝트에서 따온 예문 하나는 뺐다 |
| `docs/harness/workspace-instructions.md` | 개발 세션을 띄운 작업 공간의 지시와 자동 메모리 가운데 Tracemark 작업에 닿은 것. 공개 전 점검, 다른 프로젝트는 읽기만, 요청하지 않은 실행을 하지 않음 등 |
| `AGENTS.md` | 이 저장소에서 일하는 에이전트의 운영지침: 표준 라이브러리만 쓴다, simple ledger의 코드와 원장 형식은 바꾸지 않고 adapter 길로만 쓴다, Hook은 에이전트를 멈추지 않는다, 바꾼 뒤 단위 시험과 재생을 돌린다, 대화 기록은 저장소에 복사하지 않는다 |
| `CLAUDE.md` | `@AGENTS.md` 한 줄. Claude Code가 `AGENTS.md`를 읽게 한다 |
| `docs/inspection_brief.md` | Inspection 지시문. 새 세션의 에이전트(Fable 5.2)에게 대상 커밋의 분리된 worktree에서 읽기 전용으로 정한 것과 만든 것을 맞대어 읽고, 정해진 형식의 보고서 하나를 내게 한다. 첫 마일스톤에서 두 번 돌렸다(`docs/milestone1.md` 4절, 보고서는 `evidence/m1/inspection_round*.md`) |

### Tracemark를 붙인 프로젝트의 설정

| 파일 | 쓰임 |
| --- | --- |
| `docs/claude-settings.example.json` | Tracemark를 붙인 프로젝트의 `.claude/settings.json` 예. simple ledger의 Hook 셋(SessionStart, UserPromptSubmit, Stop)과 Tracemark의 Hook 넷. `<Python>`과 `<Tracemark>`는 `tracemark install`이 그 PC의 절대 경로로 채운다 |
| `<프로젝트>/.githooks/` | Commit Binder의 git Hook 셋. `tracemark install`이 쓴다. 내용은 `tracemark/commit.py`의 `HOOK_SCRIPT` |
| `scenario/run_sessions.py`, `scenario/three_sessions.py` | 시연 에이전트에게 준 프롬프트(넷, 셋). 시연 프로젝트는 이 저장소의 `CLAUDE.md`가 닿지 않도록 시스템 임시 폴더에 만든다. 사용자 전역 지시는 시연 세션에도 들어간다 |

이 프로젝트는 MCP 서버와 Skill을 설정하지 않는다. 개발 중에는 Claude Code 데스크톱 앱의 내장 브라우저로 README 이미지의 뷰어 화면을 확인했다. API Key는 쓰지 않는다. 라운드 요약과 시연 세션은 설치된 Claude Code CLI의 로그인을 쓴다.

## 폴더

| 경로 | 내용 |
| --- | --- |
| `tracemark/` | `recorder.py`(Run Recorder), `binder.py`(Evidence Binder), `stale.py`(Stale Propagator), `commit.py`(Commit Binder), `verify.py`(`tracemark verify`), `hook.py`(Claude Code Hook 진입점), `githook.py`(git Hook 진입점), `cli.py`(명령), `common.py`(경로, 잠금, 비밀 가림, git, 원장 읽기) |
| `replay/` | Evidence 제출 25건 재생, Stale 전파 재생, verify 재생, 실행 ID 재사용과 등록 시험 명령 재생 |
| `scenario/` | 3-tank 시연 세션(첫 마일스톤의 넷, 세 세션 시연), Stop Hook 시험 |
| `tests/` | 단위 시험 |
| `evidence/m1/` | 첫 마일스톤 점검의 출력 |
| `evidence/m2/` | 두 번째 마일스톤 점검의 출력 |
| `docs/` | 계획(`plan.md`), 실행 기록 형식(`run_record.md`), 마일스톤 기준과 결과(`milestone1.md`, `milestone2.md`), Inspection 지시문, 설정 예, 개발에 쓴 Harness 사본(`harness/`), README 이미지(`images/`) |
| `vendor/simple_ledger.zip` | 10주차 강의 첨부 원본 (SHA-256 `c26e1d3f209c7391ed758146f2c5e4ae09605f7b3c044bae90a0328c80ee0638`) |
| `work/` | 재생이 만드는 프로젝트와 Inspection용 worktree (git 제외) |

## 한계

- 셸을 쓸 수 있는 에이전트가 `runs.jsonl`을 직접 고치는 일은 막지 못한다.
- 시험 자체의 질(아무것도 확인하지 않는 시험)은 보지 않는다. 등록 시험 명령 대조는 Contract가 Done when에 시험 명령을 적었을 때만 한다. 명령이 맞는지는 낱말로 보므로, 같은 일을 다른 꼴로 부른 명령(`python -X utf8 -m unittest`)은 다른 명령으로 본다.
- 같은 실행을 한 답(라운드)의 Evidence 여럿이 인용하는 것은 재사용으로 보지 않는다.
- Stale은 Evidence가 적은 파일과 명령이 부른 시험 파일만 본다. 그 파일이 부르는 다른 파일(간접 의존)이 바뀐 것은 잡지 못한다. Decision으로는 퍼뜨리지 않는다.
- 대조는 다음 프롬프트 때 한다. 세션의 마지막 답에 남긴 Evidence는 다음 세션의 첫 프롬프트 때 대조된다.
- Tracemark의 note는 simple ledger의 adapter 길로 들어가서 원장에는 `author: "agent"`로 남는다(그 commit 사건만 `author: "adapter"`). 뷰어에는 에이전트의 note처럼 보이고, 글머리 `[Tracemark]`와 `via: "tracemark"`로만 구별된다.
- `git commit --no-verify`로 만든 커밋은 Commit Binder를 거치지 않아 실행 기록과 trailer가 빠진다. `tracemark verify`가 그 커밋을 실패로 보고한다. merge 커밋은 verify가 보지 않는다.
- verify는 커밋된 원장만 읽는다. 커밋한 뒤 남긴 Evidence는 원장을 다시 커밋해야 verify에 보인다.
- trailer의 Evidence는 커밋할 때 원장에 있던 것이다. 에이전트는 보통 커밋한 뒤 답 끝에 Evidence를 남기므로, trailer는 그 커밋이 건드린 파일을 앞서 받친 Evidence를 가리킨다.
- Claude Code만 지원한다. Codex 기록기는 계획에서 뺐다(`docs/plan.md`의 줄이는 순서 2).
- 붙인 프로젝트용 CI 템플릿(`docs/ci/tracemark-verify.yml`)은 GitHub Actions에서 돌려 보지 않았다. 같은 `python -m tracemark verify` 명령은 Tracemark 자신의 CI(Ubuntu, Windows)의 재생 안에서 돈다.
- 낡은 잠금을 치울 때 두 대기자가 겹치면 둘 다 들어갈 수 있다(Inspection 2회차 지적 19). 30초 넘게 잠금을 쥔 Hook이 있을 때만 생긴다.
