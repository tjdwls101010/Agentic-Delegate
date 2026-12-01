# delegate에 agy 엔진을 붙인다

> **구현 뒤 달라진 결정과 실측은 같은 폴더의 `261201_agy 구현 기록.md`에 있고, 이 파일의 해당 줄도 고쳤다. 다르면 기록을 따른다.**

> **구현 세션 첫 동작:** `ToolSearch("select:TaskCreate,TaskUpdate,TaskList")`로 트래커를 열고 아래 "단계"와 "레포 밖"을 태스크로 만든다(description = 그 단계의 완료 판정). `coding`·`skill-maker`·`delegate` 스킬을 `Skill`로 연다. 이 파일을 `.claude/plans/261201_agy/`로 옮겨 PR ①에 넣는다(앞 작업의 `261127_delegate/` 관례). 실측 원자료는 스크래치패드에만 있었으므로 픽스처는 아래 "재캡처"의 명령으로 다시 뜬다.

## Context

`delegate` 스킬(v0.1.1)은 GPT(Codex CLI)·Claude(headless Claude Code) 두 엔진의 작업자를 한 명령 표면으로 관리한다. 성진은 여기에 Google Antigravity CLI(`agy`, 이 맥에 1.5.20 설치·로그인됨)를 **세 번째 엔진 `agy`**로 붙이기를 원한다. 참고 문서는 `.tmp/docs_gemini.md`(= `https://antigravity.google/docs/cli/headless.md`와 동일, diff 확인)다. agy를 무엇에 쓸지는 "써 보며 정한다"이므로 SKILL.md는 고르는 규칙 없이 **오케스트레이터가 못 보는 사실**만 싣는다. 결과물은 skill-maker의 틀(여섯 속성, 「Code the skill bundles」, 「When the skill is done」)과 기존 레포 규칙(`AGENTS.md` — 같은 내용의 `CLAUDE.md`는 작업 트리에서 지워진 상태: help가 계약, 엔진 CLI 단위는 `engine/`만 import, 기대값은 실캡처에서, 모델 이름 없음)을 따른다. 끝나면 v0.2.0을 릴리스하고, 전역 `~/.claude/CLAUDE.md`의 delegate 항목에 agy를 더한다. 스킬 밖에서는 codex처럼 agy도 성진의 전역 지침(`~/.claude/CLAUDE.md`)과 스킬(`~/.claude/skills`)을 받게 연결한다. 성공 기준은 품질 하나다.

## 합의 장부

### 결정

| 내용 | 출처 |
|---|---|
| 목표 = 위 Context. agy의 용도는 정하지 않는다 — SKILL.md는 사실만, 순위·기본값 없음 | 성진 |
| 엔진 이름 **`agy`**(기존 두 엔진처럼 CLI 이름). help는 "Google's Antigravity CLI"로 풀어 쓴다. description 트리거에 gemini·제미나이·antigravity·안티그래비티·agy | 성진(클로드 추천). 근거: agy는 Claude 모델도 돌리므로 `gemini`는 계열 이름처럼 오해된다 |
| agy 엔진은 **`agy models`가 보이는 모든 모델**(Gemini와 Claude)을 받는다. SKILL.md는 "모델 계열은 엔진이 아니라 모델이 정한다, 한도 풀은 엔진과 그룹이 정한다"를 사실로 싣는다 | 성진(대조 15개 모두 수용) |
| agy에 **`send`를 붙인다**: 다음 턴으로만 들어감, `--interrupt`는 거부(exit 1 + `instead`: 기다리거나 stop 뒤 resume) | 성진(클로드 추천) |
| agy **예약은 넣지 않는다**(`SCHEDULE_ENGINES`는 claude만). 필요해지면 별도 PR | 성진(클로드 추천) |
| 전역 `~/.claude/CLAUDE.md` delegate 항목: 엔진 목록에 Gemini(agy)를 넣고 **agy 기본 모델은 `gemini-4-neon(high)`**. 초안을 성진에게 보이고 승인 뒤 `~/.claude` 레포(Agentic-Coding)에 PR | 성진 |
| agy 전역 지침·스킬을 codex처럼 연결한다(`~/.gemini/AGENTS.md`, `~/.gemini/config/skills.json`; 아래 "레포 밖 A") | 성진 |
| 구현 뒤 **v0.2.0 릴리스**(README·CHANGELOG·plugin.json·marketplace.json, 태그, GitHub 릴리스) | 성진(클로드 추천) |
| 프로필 매핑(아래 "프로필")은 클로드 결정: read-only·write는 기존 엔진과 같은 경계를 실측으로 맞췄고, `full`은 `--dangerously-skip-permissions`. 근거: agy의 `auto`(분류기) 모드는 이 계정에서 막혀 default로 조용히 떨어졌다(stderr 경고뿐) — `full`이 계정 종류에 따라 다른 것이 되면 안 된다. codex `full`(샌드박스 없음)과 같은 의미 | 클로드(근거 실측) |
| 모델·effort 규칙(agy; `start`·`resume`·`batch` 공통): 기본 slug(`models`의 `model`)는 그 모델이 받는 `--effort` 필수 / effort 접미 slug(`models`의 `slugs`에 있음)는 effort를 품으므로 `--effort` 생략 가능, 같은 값은 허용, 다른 값은 exit 2 / effort를 받지 않는 모델(`efforts: []`)에 `--effort`는 exit 2 / 목록을 읽지 못하면 검사하지 않고 agy에 맡긴다(빈 목록으로 해석하지 않음 — 첫 턴의 오류가 알린다) / 등록된 대화의 재개는 기록한 model·effort를 잇고, `--model`을 바꾸면 기록한 effort를 물려주지 않는다(새 모델의 규칙을 다시 적용). 근거: 실측(Orchestrator에 `--effort` 오류, 접미 slug와 다른 `--effort` 충돌) | 클로드(GPT 리뷰 5 반영) |
| `quota_exhausted`·한도 사전 거부의 `instead`: 엔진이 셋이 되었으므로 `--engine <engine>` 자리표시와 함께 `engines`(다른 엔진 이름 목록)를 준다. 문자열 `instead` 계약은 유지하고 cwd·profile·`--project`/`--runs-dir`를 보존한다. 다른 엔진들의 한도를 그 자리에서 읽지는 않는다(claude 2초·agy 5초가 거부 응답마다 붙으므로). agy가 거부된 경우 이미 읽은 `/usage`에서 **다른 agy 그룹**이 남아 있으면 `same_engine`(그 그룹의 모델로 같은 엔진에서 시작하는 명령, 계열이 바뀔 수 있다는 `why`)을 함께 준다. `batch`의 멤버 거부도 `engines`·`same_engine`을 잃지 않는다 | 클로드(GPT 리뷰 8 반영) |
| agy의 `quota_exhausted`는 **엔진이 한도라고 말한 신호를 실캡처로 확인한 뒤에만** 판정한다. 그 전까지 한도로 보이는 실패도 원래 `failed`(+`error`)로 두고, 실패 뒤 결과 헤더에 그 모델 그룹의 잔량을 `quota` 진단으로 보여 준다(판정에 쓰지 않음). 근거: 실패 직후 잔량 0은 원인의 증거가 아니다(다른 작업자가 같은 그룹을 썼을 수 있고, `useG1Credits`가 켜져 있으면 0 이후에도 돈다) | 클로드(GPT 리뷰 2 반영) |
| agy 사전 거부는 ① 모델이 `/usage` 그룹 하나에 유일하게 매칭되고 ② 사용자 settings의 `useG1Credits`가 꺼져 있음이 확인되고(읽지 못하면 거부하지 않음) ③ 그 그룹의 소진된 버킷의 `reset_time`이 미래(epoch 아님)일 때만. 두 창이 함께 소진이면 `resets_at`은 늦은 쪽 | 클로드(GPT 리뷰 2 반영) |
| 프로필 경계를 강제할 수 없으면(단계 1 프로브에서 깨지면) 그 프로필로의 agy 시작을 **exit 1로 거부**하고 이유를 말한다 — 느슨한 프로필을 같은 이름으로 내보내지 않는다 | 클로드(GPT 리뷰 1 반영) |
| 조용한 거부로 끝난 agy 턴(SUCCESS인데 빈 응답 + `denied_actions`)은 상태는 `completed`로 두되 claude와 같은 **`possibly_blocked` attention**을 붙인다 — 그룹 대기·집계에도 드러난다. SKILL.md는 "프로필을 올려라"가 아니라 "거부된 행동과 그 일에 필요한 권한을 보고 정한다"고 쓴다(작은 권한 문제가 샌드박스 해제로 번지지 않게) | 클로드(GPT 리뷰 6 반영) |

### 사실 (출처: 이 계획 세션의 실측, agy 1.5.20, 스크래치패드 `.../scratchpad/agy/`; 공식 문서 `antigravity.google/docs/{cli/headless,cli/reference,settings,permissions,sandbox,cli/modes}.md`)

- **이벤트**: `--output-format stream-json`은 `init`(conversation_id, `init.model`은 `--model`을 줄 때만, `permission_mode`는 실제 `toolPermission` 값 — `request-review`·`proceed-in-sandbox`·`always-proceed`, `json_schema`, `expanded_commands`) → `step_update`(`step_type`: user_input·agent_response·tool·checkpoint·system_message·finish; `state`: ACTIVE·DONE·**ERROR**(문서에 없음); tool 스텝의 `tool_info.error`는 `{type: TOOL_ERROR, message}`) → `result`(status·response·error·`finished_reason`·num_turns·usage, 그리고 문서에 없는 **`denied_actions: [{action, display_name}]`**). 오류 `result`는 init 없이 오기도 한다(잘못된 모델).
- **조용한 실패**: 승인이 필요한 도구(Ask로 떨어지는 것: 샌드박스 밖 명령, 작업공간 밖 읽기, 웹, MCP)가 headless에서 거부되면 **그 턴이 그 자리에서 끝나고** exit 0, `status: SUCCESS`, 빈 응답이다. 거부는 `result.denied_actions`와 stderr 한 줄(`jetski: no output produced — a tool required the "command" permission … auto-denied …`)에만 남는다(accept-edits·read-only 실측). 거부 뒤의 도구 스텝은 효과 없이 `DONE`으로 찍힌다(작업 디렉터리 밖 `write_file`이 `DONE`·오류 없음인데 파일이 없었다) — **도구 이벤트만으로 파일이 바뀌었다고 할 수 없다.** deny 규칙에 걸린 거부는 다르다: 오류 스텝만 남고 턴은 계속된다.
- **모델·effort**: `agy models`가 `slug\tlabel`을 준다(이 계정: Gemini 4 Neon/Carbon/Hydrogen 각 effort별, Orchestrator 3종, Claude Opus·Sonnet 5.5 각 effort별 — 문서의 목록과 다르다, 문서 예시 `gemini-3.8-flash-medium`은 이 계정에서 "not recognized"). `--model <기본 slug> --effort <e>`가 된다(`gemini-4-hydrogen --effort low`, `claude-sonnet-5-5 --effort low` 성공). effort 접미 slug에 다른 `--effort`는 오류("conflicts with --effort=high"), 같은 값은 성공. Orchestrator에 `--effort`는 오류. 잘못된 모델은 exit 1 + 오류 envelope(사용 가능 목록 포함).
- **한도**: `agy -p /usage --output-format json`(모델 호출 없음, 약 5초, 턴 0)의 `command.data.groups[]`: 그룹마다 `name`, `description`("Models within this group: Gemini 4 Neon, …"/"Claude Opus 5.5, Claude Sonnet 5.5" — 표시 이름), `buckets[]`(`id` gemini-weekly·gemini-5h·3p-weekly·3p-5h, `window` weekly·5h, `remaining_fraction`, `reset_time`). 쓰지 않은 그룹은 `reset_time`이 `1970-01-01T00:00:00Z`. 모델↔그룹은 `agy models`의 label에서 `(effort)`를 뗀 표시 이름으로 맞춘다(이름 없는 매핑). 한도가 실제로 다한 런의 오류 문장은 **캡처하지 못했다**. 설정 `useG1Credits`가 켜져 있으면 한도 뒤 AI 크레딧(유료)을 쓴다(문서; 성진의 settings에는 없음 = 꺼짐).
- **권한**(문서 settings·permissions + 실측): `--settings '<JSON>'`은 세션 한정, 파일에 저장되지 않는다. 키: `agentMode`, `toolPermission`(request-review·proceed-in-sandbox·always-proceed·strict), `enableTerminalSandbox`, `allowNonWorkspaceAccess`, `permissions.{allow,ask,deny}`(`action(target)`, Deny > Ask > Allow, 모든 모드에서 deny 적용), `artifactReviewPolicy`. 샌드박스는 작업공간+temp만 쓰기, 네트워크 없음. `--mode auto`는 이 계정에서 "not available for this account; continuing in the default mode"(stderr만). `--mode plan`은 조사가 아니라 `~/.gemini/antigravity-cli/brain/<id>/implementation_plan.md`를 쓰고 끝났다.
- **프로필 실측**(같은 프롬프트: 도구로 a.txt 쓰기 / 셸로 b.txt·TMPDIR 쓰기·`python3 t.py` / curl):

  | 후보 | 도구 쓰기 | 셸이 작업 디렉터리에 쓰기 | TMPDIR·테스트 | 네트워크 | init `permission_mode` |
  |---|---|---|---|---|---|
  | `--settings {"permissions":{"deny":["write_file(*)"]},"toolPermission":"proceed-in-sandbox","enableTerminalSandbox":true,"agentMode":""}` | 거부(오류 스텝, "Matches user-configured deny rule") | **거부**(`operation not permitted`) | 됨 | 없음 | proceed-in-sandbox |
  | `--mode accept-edits --settings {"toolPermission":"proceed-in-sandbox","enableTerminalSandbox":true}` | 됨 | 됨 | 됨 | 없음 | proceed-in-sandbox |
  | `--dangerously-skip-permissions` | 됨 | 됨 | 됨 | **됨**(200) | always-proceed |
  | `--mode accept-edits`만 | 됨 | 셸 자체가 거부됨(조용한 실패) | — | — | request-review |
  | 플래그 없음(=default) | 됨, /tmp 아래 작업 디렉터리 밖도 씀 | 됨 | 됨 | 없음 | request-review |
- **드라이버 argv로 다시 잰 것**(`agy --input-format stream-json --output-format stream-json …`, 프롬프트는 stdin): `init`은 stdin을 기다리지 않고 약 4–5초 뒤 온다(메시지를 6초에 써도 init이 먼저). 잘못된 모델은 init 없이 `result` ERROR + exit 1. read-only·full·SIGINT(`interrupted`, exit 1)는 `-p`와 같다. **조용한 거부는 턴을 그 자리에서 끝낸다**: 거부된 run_command 뒤의 도구 스텝은 효과 없이 `DONE`으로 찍히고 `result`는 SUCCESS·빈 응답·`denied_actions`(deny 규칙에 걸린 하드 거부는 오류 스텝만 남기고 턴이 계속된다). `--json-schema`는 턴마다 그 턴의 `result`에 `structured_output`을 준다. 재개는 이번엔 6초였다. **턴 중 보낸 `/model`은 세션을 exit 2로 끝내고, 그 ERROR `result`의 `response`에는 이전 턴의 답이 그대로 들어 있다**; `--disable-slash-commands`를 주면 `/…`가 평문으로 모델에게 간다 — 그래서 드라이버는 이 플래그를 늘 준다(스킬 확장도 꺼진다).
- **도구 이름과 스킬**(드라이버 argv): 이벤트의 `tool_name`은 정규화된 이름(`read_file`, `write_file`, `edit_file`, `run_command`, …)이고 `init.tools` 목록의 이름(`write_to_file`, `replace_file_content`, `view_file`, …)과 다르다 — 해석은 이벤트 이름 기준, 미지의 이름은 `tool <name>`으로. read-only의 `write_file(*)` 거부는 `edit_file`도 막았다(오류 스텝, 파일 그대로). `--disable-slash-commands`를 줘도 작업자는 `.agents/skills/<name>/SKILL.md`를 스스로 찾아 읽고 썼다(꺼지는 것은 `/name` 확장뿐).
- **샌드박스 안 실행**: 리뷰한 GPT 작업자(codex read-only 샌드박스)에서 `agy models`가 로컬 소켓 바인딩 거부로 실패했다 — agy는 실행 중 로컬 소켓을 연다. 스킬의 CLI는 샌드박스 밖(사용자의 셸)에서 돈다.
- **재개**: `--conversation <id>`는 다른 cwd에서도 이어졌다(대화는 id로 찾는다). step_index가 이어지고 `usage`·`num_turns`·`duration_seconds`는 누적이다. 재개 턴이 느렸다(사소한 답에 64초·112초). `--continue`는 "가장 최근 대화"라 쓰지 않는다.
- **중단**: SIGINT → `result` `status: ERROR`, `error: "interrupted"`, `finished_reason: interrupted`, exit 1, stderr "root agent idle; waiting for 1 background task(s) to finish". 그 대화는 재개된다(백그라운드 셸은 멈춰 있었다).
- **턴 중 입력**: `--input-format stream-json --output-format stream-json`에서 턴 도중 쓴 `user` 이벤트는 그 턴이 끝난 뒤 다음 턴으로 돌고, 턴마다 `result`가 하나씩 나온다(`num_turns` 1→2). 끊는 수단 없음(`control_request`는 세션을 오류로 끝낸다 — 문서). stdin을 닫으면 진행 중 턴을 마치고 exit 0.
- **스키마**: `--json-schema <파일>`이 stream-json에서 `init.json_schema`와 `result.structured_output`을 준다(`finish` 스텝 동반).
- **프롬프트**: `-p "-x …"`, `--disable-slash-commands`로 `/…` 프롬프트 모두 그대로 전달됨. 긴 셸 명령은 agy가 백그라운드 작업으로 돌리고 `system_message` 스텝으로 끝을 알린다.
- **작업자가 보는 것**: 작업 디렉터리에서 저장소 루트까지의 **`AGENTS.md`와 `GEMINI.md`를 모두 읽었다**(git 레포 하위 디렉터리에서 실측; 문서: 파일당 24KB, 규칙 합계 20k 토큰). 문서 `antigravity.google/docs/rules.md`: 작업공간 규칙은 `AGENTS.md`·`GEMINI.md`·`.agents/AGENTS.md`·`.agents/GEMINI.md`·`.agents/rules/*.md`, **전역 규칙은 `~/.gemini/AGENTS.md`·`~/.gemini/GEMINI.md`·`~/.gemini/config/{AGENTS,GEMINI}.md`·`~/.gemini/config/rules/*.md`(frontmatter)**, 플러그인 규칙 `~/.gemini/config/plugins/<p>/rules/` — 모두 합쳐 들어간다. 성진의 맥에는 지금 전역 규칙 파일이 하나도 없다 — 성진 요청으로 "레포 밖 A"가 codex처럼 연결한다(`~/.codex/AGENTS.md`·`~/.codex/skills`는 `~/.claude/CLAUDE.md`·`~/.claude/skills`로의 심링크). 스킬은 `.agents/skills/`·`~/.gemini/config/`의 skills.json(문서). 성진 환경: `~/.gemini/config/hooks.json`(Orca 훅, 모든 도구 전후), 활성 플러그인 `swarm`, `~/.gemini/GEMINI.md` 없음. 도구 목록에 `search_web`, `read_url_content`, `browser_*`, `browser_subagent`, `generate_image`, `invoke_subagent`, `define_subagent`, `schedule`, `send_message`, `call_mcp_tool`. Claude Code의 설정(MCP·훅·settings)은 보지 않고, CLAUDE.md·스킬은 사용자가 `~/.gemini`에 연결해 둘 때만 본다. 웹 읽기(`read_url`)·MCP는 기본 Ask → read-only·write에서는 조용히 거부될 것으로 보인다(미실측, 단계 1 프로브 ④). **[구현: 웹·MCP는 실측했다 — `search_web`는 모든 프로필에서 되고(서버 쪽 검색), 페이지를 읽는 도구·브라우저는 headless 작업자에게 주어지지 않는다(init 목록엔 있음). MCP는 설정된 서버가 없어 미실측. read-only 샌드박스는 localhost를 들을 수 있다; 구현 기록 ④·PR③]**
- **재귀 금지**: 작업자 env의 `DELEGATE_RUN` 표식이 agy의 `run_command` 셸까지 전달됐다(`marker=probe-123`) — 기존 `refuse_inside_worker`가 agy 작업자 안에서도 막는다.
- **설정·저장 위치**: `~/.gemini/antigravity-cli/{settings.json, conversations/<id>.db, brain/<id>/, log/}`. untrusted 작업공간에서도 headless는 그대로 돌았다. `agy --version` → `1.5.20`.
- **기존 코드의 두 엔진 전제**(grep): `runs/create.py:47 other_engine`(다른 엔진 하나), `:51 handover`(그 `why`의 "it is another model family"는 agy가 Claude 모델을 돌리면 거짓 — 다른 엔진은 다른 한도이고, 계열은 고르는 모델에 달렸다고 고친다), SKILL.md "When a limit runs out"의 "Switching engines switches model family"(같은 이유로 고친다), `runs/commands.py:28-61`(session/thread 낱말), `observe/snapshot.py:34`, `cli.py`의 `ROOT_DESC`·`ROOT_EPILOG`·`PROFILE_HELP`·`ENGINE_HELP`·`MODEL_HELP`·`EFFORT_HELP`·`RUN_EPILOG`·각 `*_DESC`의 "two engines/the other engine/codex:… claude:…", `README.md`, `.claude-plugin/plugin.json` description, 레포 `AGENTS.md` 첫 줄, `delegate/__init__.py` docstring, `tests/test_structure.py`의 `KINDS`·`ENGINE_SYSTEMS`, `tests/test_install.py:48 MODEL_NAMES`·`:75`(SKILL.md의 백틱 명령 중 `claude …`만 외부 CLI로 제외 — `agy …`도 제외해야 `agy --conversation <id>`가 통과)·`:38`(description 1,024자 상한 — 트리거를 더하면 넘을 수 있으니 줄인다), `tests/test_cli_contract.py:57,69,73`(`--engine {claude,codex}`·`read-only  codex:` 줄 등 직접 검사), `tests/support/harness.py:31-35,164`(PATH에 `fake_agy`가 없으면 기본 스위트가 진짜 `agy`를 부른다 — 반드시 추가), `tests/e2e/run_e2e.py`(PATH·상황 입력), `tests/smoke_real_delegate.py:23-30`(두 모델 변수가 없으면 클래스 전체 skip), `doctor.py`의 "neither … nor …", `batch/spawn.py:108`(멤버 거부에서 `instead`만 전달), `tests/test_models_quota.py:64`(`instead`에 `start --engine claude|codex`를 직접 검사), `SECURITY.md`(로그인·권한 설명), `CONTRIBUTING.md`(스모크 명령), SKILL.md 대응표의 "both"와 예약 행.

### 대조 실행 (SKILL.md 「Choosing the engine」 근거)

skill-maker 「Contrast with the default」. 빈 디렉터리에서 `claude -p --safe-mode --restricted --permission-mode acceptEdits --model opus --output-format json "<prompt>"`, $0.12, denials 없음. 프롬프트 = 앞 계획(`261127_delegate/…한 스킬로.md` "대조 실행")의 12개 상황에 세 엔진 사실 문단과 상황 3개를 더한 것. 더한 agy 사실 문단 원문:

```
- **Antigravity worker** (Google's Antigravity CLI, `agy -p`): runs whichever model you name from its list, which holds Google Gemini models and also Claude models (Opus, Sonnet). It loads GEMINI.md and AGENTS.md files from its directory up to the repository root, the user's Antigravity hooks and plugins, and skills under `.agents/skills/`; it does not see Claude Code's CLAUDE.md, skills or MCP servers. Its own tools include web search, a browser it drives, and image generation. Profiles: read-only (no file edits; shell in a sandbox writing only temp, no network), write (edits its directory; shell in the sandbox, no network), full (every tool call approved, no sandbox, network). Uses the user's Google subscription quota, in two separate groups — one for Gemini models, one for the Claude models it serves — each with 5-hour and weekly windows, apart from the Claude and ChatGPT subscriptions. A message sent mid-turn waits until the turn ends and runs as the next turn; it cannot interrupt. When a tool call needs approval it cannot get, the run still ends successfully with whatever it said, and the denial is listed apart from the answer.
```

더한 상황: 13 "3번 계획을 GPT와 네가 검토했고 성진이 독립된 읽기를 하나 더 원함, Claude 5시간 창 95%" / 14 "4번 채점 4라운드가 지금인데 Claude 5시간 창이 3시간 동안 소진" / 15 "agy read-only 작업자에게 테스트를 돌리게 했더니 completed + 'All 212 tests pass.'". 6번에 "Antigravity's Gemini group is at 3%"를 더했다.

기본 클로드의 선택(성진 15개 모두 수용 — S6 기준): 1 agy Gemini 균형 write / 2 Claude 6개 최고 full / 3 GPT 최고 read-only / 4 Claude Sonnet read-only / 5 Claude 최고 write / 6 agy Gemini 그룹 write / 7 직접 / 8 agy의 Claude Opus로 인계(write) / 9 Claude Opus read-only ×5 / 10 직접 / 11 Claude 예약 full / 12 GPT 최고 read-only / 13 agy Gemini 최고 read-only / 14 agy의 Claude Sonnet read-only / 15 거부 목록을 보고 직접 다시 돌림. **결론: 사실이 있으면 기본 클로드가 세 엔진을 성진처럼 나눈다 — SKILL.md의 일은 위 사실을 정확히(구현 뒤 실측값으로) 싣는 것.** 특히 계열≠엔진(13·14), 조용한 거부(15)는 사실 문단이 없으면 기본 클로드가 알 수 없는 것이다.

## 설계

### 프로필 (`engine/agy.py`가 argv로 번역, 매 턴 다시 준다)

모든 프로필에 공통으로 `--settings`에 `"artifactReviewPolicy":"always-proceed"`를 넣는다(단계 1 프로브 ③: 기본값에서는 이 키 없이도 멈추지 않았다. 사용자 settings가 산출물 리뷰를 요구해도 headless에서 누구도 답할 수 없으므로 프로필이 값을 고정한다 — 구현 기록).

| 프로필 | argv | 경계(help에 쓸 말) |
|---|---|---|
| read-only | `--settings {"permissions":{"deny":["write_file(*)", …사용자 settings.json의 permissions.deny],"allow":["read_file(*)","write_file(<home>/.cache)"]},"toolPermission":"proceed-in-sandbox","enableTerminalSandbox":true,"agentMode":"",…}` | 어디든 읽고(`read_file(*)` 허용 — 없으면 작업 디렉터리 밖 읽기가 조용히 거부되어 턴이 끝난다, 실측 `/etc/hosts`), 파일 편집 도구(`write_file`·`edit_file`) 거부, 셸은 샌드박스(작업 디렉터리 포함 쓰기 불가 — 허용 규칙을 넣어도 `operation not permitted` 실측, TMPDIR만, 네트워크 없음) — 테스트·빌드를 돌려 출력을 가져온다. 샌드박스 밖이 필요한 명령·웹·MCP는 조용히 거부되어 턴이 끝나고 `permission_denials`에 남는다 |
| write | `--mode accept-edits --settings {"permissions":{"allow":["read_file(*)","write_file(<home>/.cache)"]},"toolPermission":"proceed-in-sandbox","enableTerminalSandbox":true,…}` | 작업 디렉터리 편집, 셸은 같은 샌드박스(작업공간+temp 쓰기, 네트워크 없음). 작업공간 밖 편집이 막히는지는 **단계 1 프로브 ②가 정한다**(지금 근거는 `--mode accept-edits`만 준 런에서 temp 아래 경로였을 뿐이다) | **[구현: 프로브 ② 결과 — write에서 작업 디렉터리 밖 편집은 조용한 거부로 턴을 끝낸다(agy 자신의 계획 산출물 `~/.gemini/antigravity-cli/brain/`은 예외), 셸의 밖 쓰기는 샌드박스가 막는다; 구현 기록 ②]**
| full | `--dangerously-skip-permissions --settings {…공통…}` | 모든 도구 호출 승인, 네트워크, 샌드박스 없음(codex full과 같음) |


**단계 1 프로브 ①로 정해진 것(구현 기록):** `--settings`는 사용자 settings.json의 `permissions.allow`·`deny`를 키 단위로 목록째 대체한다. 그래서 read-only의 deny에는 사용자 deny 규칙을 합쳐 넣는다(그러지 않으면 사용자가 막아 둔 것을 read-only가 푼다). read-only·write에서 사용자 allow 규칙은 대체되어 프로필을 넓히지 못하고, full에서는 사용자 allow·deny가 그대로 적용된다. 샌드박스는 `write_file` allow 경로를 읽기-쓰기로 마운트하므로 두 프로필 모두 `write_file(<home>/.cache)`를 허용해 uv·pip 캐시를 쓰게 한다(claude·codex read-only와 같은 경계; 구현 기록 ⑥). `profile_exceptions`는 settings.json을 읽지 못해 deny를 합칠 수 없을 때와 `allowNonWorkspaceAccess: true`(효과 미실측)만 보고한다.
응답의 엔진별 필드: `permission_mode`(init이 보고한 `toolPermission`), `mode_mismatch`(init이 기대와 다르거나 stderr에 "not available … continuing in the default mode"; claude처럼 표시만 하고 런을 멈추지 않는다 — SKILL.md의 기존 문장 "treat what it may do as unknown"이 agy에도 맞게), `profile_exceptions`(사용자 설정이 프로필을 넓히는 곳 — 단계 1 프로브 결과로 정함). **[구현: `mode_mismatch`는 init의 `permission_mode`가 프로필의 기대값과 다를 때만 — 스킬은 `--mode auto`를 주지 않으므로 그 stderr 경고가 날 자리가 없다; 구현 기록]**

### 엔진 어댑터 대응 (`engine/__init__.py`의 계약을 `agy`가 채우는 법)

계약 함수마다 따를 기존 구현(“claude처럼”= `engine/claude.py`, “codex처럼”= `engine/codex.py`의 같은 이름):

| 함수 | agy |
|---|---|
| `settings(flags, record, command, cwd)` | 위 모델·effort 규칙 + profile(기본 write) + schema(codex·claude처럼 파일을 읽어 JSON 객체를 확인하고 **텍스트를 `schema_text`로 기록**, `--json-schema`에는 그 텍스트를 인라인으로 — agy는 문자열도 받는다(문서·`--help`); 재개는 기록한 텍스트를 다시 준다) + `changed`; 엔진 태그 `engine: "agy"` | **[구현: schema는 codex처럼 런 디렉터리의 `schema.json` 경로로 준다 — 실캡처가 경로로 떴고, 인라인 JSON 문자열은 실측하지 않았다; 구현 기록]**
| `check_installed()` | `agy`가 PATH에 없으면 Refusal("install the Antigravity CLI"); 버전이 하한 미만이면 Refusal |
| `new_native_id` / `check_native_id` / `discover_native_id` | None(codex처럼) / UUID 형식 아니면 exit 2 / events의 첫 `conversation_id` |
| `unregistered_note()` | codex처럼: "이 대화는 레지스트리에 없었다; 준 profile·model·effort로 돌고 이제부터 기록된다" |
| `prepare(meta, prompt, …)` | (argv, 첫 메시지 텍스트): 머리말+프롬프트를 stream-json `user` 이벤트로; 새 그룹 멤버의 checkout은 codex처럼 publish 잠금 안에서 `<run>/wt`에 잘라 meta의 cwd를 그 경로로 확정 |
| `worktree_plan` / `worktree_taken` | codex처럼(스킬이 자른 detached checkout, `worktree_taken` None) |
| `extra_meta(cwd, s)` | `stdin_open: True`, `messages: []`, `profile_exceptions`(claude처럼 — `after_publish`의 `enqueue`는 `stdin_open` 없이는 `closed`를 돌려주고 첫 메시지가 조용히 버려진다; 구현 기록) |
| `after_publish(run_dir, text, prompt)` | claude처럼 첫 메시지를 inbox에 넣는다(PR ①부터 드라이버가 그것을 stdin에 쓴다; PR ②의 응답 대응도 이 기록을 쓴다) |
| `started(meta)` / `not_started_note()` | `native_id`가 있으면 시작됨 / "agy가 15초 안에 init을 보내지 않았다 — 로그인·플래그·버전, 또는 느린 재개; `status --run`이 이유를 보인다" |
| `reply_fields(meta)` | `permission_mode`, `mode_mismatch`, `profile_exceptions` |
| `live_instead(run_id, meta, runs_dir)` | PR ①: `result --wait`이나 `stop` 뒤 `resume`(send를 안내하지 않음); PR ②부터 claude처럼 `send` 포함 |
| `send(...)` | PR ①: codex처럼 Refusal + `instead`; PR ②: 아래 |
| `is_worker_command(command)` | argv에 `agy`와 `--input-format stream-json`이 함께 있는지(stop이 재사용된 pid에 신호하지 않게) — 단계 1에서 `ps -o command=`로 실제 agy 자식 프로세스의 argv를 확인해 맞춘다 |
| `worker_env(base, markers)` | 부모 Claude 세션 식별 변수 제거 + 표식 |
| `driver(run_dir, meta, proc)` | 아래 드라이버 |
| `view` / `attention` / `log_lines` | 아래; `view`는 `claude.view_of`(engine/claude.py:486)가 돌려주는 키를 같은 이름으로 채운다: `text`(결정됐으면 답, 아니면 최신 메시지), `decided`, `json`, `schema`, `files_changed`, `usage`, `last_message`, `in_progress`, `model`, `cwd`, `rows`, `unparsed`, `retrying`(agy는 늘 False), `writing`, `rate_limit`(None), `header`, `row`, 그리고 attention이 쓰는 내부 값. 단계 1에서 `observe/`가 읽는 키를 grep해 빠짐없음을 확인하고 PR 본문에 표로 남긴다. `attention`은 끝난 런에도 계산되어(`observe/rows.py:30-37`, `observe/group.py:110`) `possibly_blocked`가 그룹 대기·집계에 닿는다 |
| `quota` / `models` / `diagnose` | 아래 |

- `NAME="agy"`, `STDIN="pipe"`, `TAKES_PRIORITY=False`.
- 실행: `agy --input-format stream-json --output-format stream-json --disable-slash-commands --model M [--effort E] [--json-schema F] [--conversation ID] <프로필 argv>`, cwd = 런 디렉터리, 첫 메시지 `{"event":"user","message":{"content": <머리말+프롬프트>}}`를 stdin으로. 머리말은 기존 두 엔진과 같은 말(아무도 답할 수 없다, 마지막 메시지가 결과다, git은 호출자 몫, 작업자를 띄울 수 없다; 그룹·체크아웃 정보).
- `new_native_id()` None, 확인은 `init.conversation_id`(15초 안에 없으면 `starting` + note — 재개 턴은 느리다). `check_native_id`: UUID 형식. `discover_native_id`: events의 첫 `conversation_id`.
- 드라이버: PR ①에서는 메시지 하나를 쓰고 그 `result`를 받으면 stdin을 닫는다(`send`는 PR ②까지 codex처럼 exit 1 + `instead`). PR ②부터는 쓴 메시지 수 = 받은 `result` 수가 되면 닫는다(대기 중 `send`까지). 답은 SUCCESS인 `result`에서만 취한다 — 세션을 끝낸 ERROR `result`의 `response`는 이전 턴의 답이다. 마지막 `result` 뒤 프로세스가 백그라운드 작업 때문에 남아 있으면 `finishing`(답 확정). 결과 판정: exit 0 + 마지막 `status: SUCCESS` → completed; `status: ERROR`·`INVALID`·`CANCELED` → failed(error 문장); `INTERRUPTED`/`error: interrupted` → interrupted(stop이 기록); `WAITING`·`RUNNING` → failed(`error`가 상태를 말함); `result` 없이 프로세스가 끝남 → failed(`error`: exit 코드와 stderr 꼬리); 모르는 status → failed(그 값을 `error`에). `quota_exhausted`는 위 결정대로 실캡처된 신호가 생길 때까지 쓰지 않는다. 외부 CLI 호출(`/usage`)은 메타 갱신 잠금 안에서 하지 않는다 — 진단용 잔량은 `result`가 읽을 때(잠금 밖) 붙인다. **[구현: `finishing`은 stdin을 닫은 뒤 `exit_grace`(5초)가 지나도 살아 있고 마지막 결과가 SUCCESS일 때만이다 — agy는 닫힌 뒤 끝나기까지 약 1초 걸려, 그 순간을 finishing으로 적으면 모든 런의 대기가 깨졌다(실 스모크). 답은 마지막 SUCCESS 결과이고, SUCCESS가 없는 런은 최신 메시지를 보인다; 구현 기록 PR① 리뷰]**
- `view`: 답(마지막 result의 `response`, 스키마 런은 `structured_output`), `permission_denials` = `denied_actions` ∪ 권한 오류 tool 스텝(`permission check failed`) ∪ stderr의 auto-denied 줄, `files_changed`(쓰기 계열 도구 — 이벤트 이름 `write_file`·`edit_file`과 단계 1 캡처에서 보이는 다른 쓰기 이름 — 가 오류 없이 DONE된 경로; 조용한 거부로 끝난 턴에서 거부 뒤에 찍힌 DONE은 넣지 않는다; `files_changed_note`: "agy가 쓰기를 마쳤다고 보고한 경로; 셸이 쓴 파일은 없고, 거부 뒤 효과 없이 DONE된 스텝은 뺐다 — git status로 확인"), `permission_denials` 중복 제거(같은 action+target은 하나; `denied_actions`·오류 스텝·stderr 줄이 같은 거부를 가리키면 하나로), `tool_calls`, `in_progress`(ACTIVE 스텝), `usage`(누적이므로 마지막 result의 값), `turns`. **[구현: `permission_denials`는 `denied_actions` ∪ 권한 오류 스텝만 — stderr의 auto-denied 줄은 관측된 모든 경우 `denied_actions`와 같은 거부라 읽지 않는다. 드라이버 argv 재캡처에서 조용한 거부는 그 자리에서 턴을 끝냈고 거부 뒤 DONE 스텝은 다시 나오지 않아, `files_changed`는 오류 없이 DONE된 쓰기·편집 스텝이다. 실패한 런의 진단 `quota`는 결과를 읽을 때가 아니라 감독자가 결과를 기록한 직후 잠금 밖에서(`driver.ended`) 읽어 `quota_after`로 남긴다 — status 목록이 실패한 agy 런마다 `/usage`를 부르지 않게; 구현 기록]**
- `attention`: 공통 `stalled`, 조용한 거부로 끝난 턴의 **`possibly_blocked`**(SUCCESS·빈 응답·거부 있음; note: "a tool call needing approval was auto-denied and ended the turn; read permission_denials"), 그리고 claude와 같은 **`finishing` 120초**(마지막 답 뒤에도 백그라운드 작업 때문에 프로세스가 남는 경우 — 실측 stderr "root agent idle; waiting for 1 background task(s) to finish"; 없으면 600초 stall까지 기다리게 된다). 재시도·한도 이벤트는 agy 스트림에 없으므로 그 둘은 없다. **[구현: `possibly_blocked`는 막힌 턴이 확정될 때 센다 — 답이 정해졌거나 그 뒤에 메시지가 이어졌을 때(마지막 턴의 결과는 세션이 끝나기 직전에 온다). 대기(`observe/wait.py`)는 메시지를 지명하는 attention을 메시지마다 한 번 보고한다: 여러 런 대기는 런의 잠금 안에서 `attention_reported`로 클레임, 단일 런 대기는 시작 때 지명한 메시지와 비교; 구현 기록 PR①·PR② 리뷰]**
- `log_lines`: `init model=… mode=… cwd=…`, `msg <text>`(agent_response 델타를 합친 것), `cmd exit=<n> <command>`(run_command 출력의 "Command exited with code N"), `edit|write <path>`, `read <path>`, `search <query>`, `browse <url>`, `tool <name>`(그 밖), `denied <action>`, `error <message>`(ERROR 스텝), `sent next <message>`, `result <status> turns=<n>`.
- `send`(PR ②): priority `next`만, inbox·16개 한도는 claude와 같은 메커니즘. `--interrupt`는 exit 1 + `instead`. 살아 있는 런이 아니면 claude와 같은 거부. `--disable-slash-commands` 덕에 `/`로 시작하는 메시지도 평문으로 들어간다(실측). 응답 대응: agy는 메시지를 FIFO로 한 턴씩 처리하므로 **stdin에 실제로 다 쓴 메시지만** 순서대로 쌓고, SUCCESS `result`가 올 때마다 맨 앞 메시지를 `answered`로 옮긴다. 세션을 끝낸 ERROR `result`는 그 시점의 맨 앞 메시지를 `failed`로, 나머지를 `unanswered`로 둔다(그 ERROR의 `response`는 이전 턴의 답이므로 답으로 쓰지 않는다). 쓰기 실패한 메시지는 `undelivered`. "inbox가 비었고 쓴 메시지 수 = 답 수"의 확인과 stdin 닫기는 `send`의 큐잉과 같은 잠금 안에서 한다(마지막 답과 `send`가 겹쳐도 메시지가 닫힌 stdin에 버려지지 않게). `status`·`result`는 claude와 같은 이름(`answered`, `unanswered`, `undelivered`, `last_message_unanswered`)으로 보인다. 스키마 런의 `json`은 마지막 SUCCESS 턴의 `structured_output`이고, `finishing`이 되면 확정이다. **[구현: `failed`/`unanswered` 구분은 두지 않았다 — claude와 같은 `unanswered` 하나(SUCCESS 없이 끝난 턴의 메시지, 답이 정해지면 결과 없는 메시지도)에 담고 오류는 `error`가 말한다. 대응은 다 쓴 메시지(`delivered_at`) 기준. `--interrupt`는 끝난 런 거부 뒤에 판단하고, 대화 id가 없으면 stop·resume을 안내하지 않는다. inbox는 끝난 런의 메시지를 받지 않고 받은 순서로 넘긴다; 구현 기록 PR②]**
- `worktree_plan`: codex처럼 스킬이 `<run>/wt`에 detached checkout(agy에는 자체 worktree 기능이 없다).
- `quota(model)`: `/usage`를 그룹으로 읽어 모델의 그룹(라벨 매칭)을 고른다. 출력 모양은 하나로 고정한다(`models`·`doctor`·거부 응답 공통):

  ```json
  {"state": "ok|exhausted|unknown", "scope": "<그룹 이름 또는 null>", "resets_at": "<ISO 또는 null>", "observed_at": "<ISO>", "source": "agy -p /usage", "credits": "off|on|unknown",
   "groups": [{"name": "<그룹>", "models": ["<표시 이름>", "…"], "windows": [{"window": "5h|weekly", "used_percent": 0.1, "resets_at": "<ISO 또는 null>"}]}]}
  ```
  `used_percent` = (1 − `remaining_fraction`)×100. `reset_time`이 epoch 0이면 `resets_at: null`. `state`: 모델의 그룹이 유일하게 정해지고 그 그룹의 어느 창이 100%이고 `resets_at`이 미래면 `exhausted`; 그룹이 안 정해지거나(모델 없음·매칭 0개 또는 2개 이상) 읽기 실패면 `unknown`; 그 밖은 `ok`. `/usage` 호출은 15초 제한, 실패는 `unknown`. **명령 단위 스냅샷**: `models`·`batch`·`start` 한 번의 실행은 `agy models`와 `/usage`를 엔진당 한 번 읽어 모든 멤버의 모델에 매핑한다(현재 `batch/spawn.py:121`이 멤버마다 `create_run`→`refuse_exhausted`→`quota`를 병렬로 부르므로, 스냅샷을 명령에서 받아 넘기는 자리를 만든다 — 다른 엔진에도 해가 없는 모양으로). **[구현: 소진 판정은 반올림한 `used_percent`가 아니라 `remaining_fraction <= 0`이다. `/usage`의 0 아닌 종료·캡처와 다른 모양·[0,1] 밖 비율은 읽기 실패(unknown). `same_engine`은 다른 그룹의 두 창을 모두 읽었고 어느 것도 다하지 않았을 때만, 템플릿에 `--effort` 없이. 명령 단위 스냅샷의 새 자리는 두지 않았다 — 프로세스 안 캐시와 잠금으로 batch가 `/usage`를 한 번 부른다; 구현 기록 PR① 리뷰]**
- `models()`: `agy models`를 기본 slug별로 묶어 `{model, display_name, efforts, slugs, group}` + `source`(`slugs`는 그 모델의 effort 접미 slug 전부 — 호출에 쓸 정확한 문자열). effort는 slug 접미가 `low|medium|high|xhigh|max`이고 label 괄호가 같은 effort일 때만(“Orchestrator (Neon)”의 괄호는 effort가 아님 → 그 slug가 곧 `model`, `efforts: []`). 읽기 실패는 `error`와 빈 `models`, 검증은 건너뜀.
- `diagnose`: report = `path`, `installed`(PATH에 있는가 — 없으면 전체 `doctor`에서는 경고, `--engine agy`에서는 blocker: 기존 규칙), `version`, `floor`(1.5.20), `verified`(1.5.20), `auth`(`ok`, `detail`: `/usage`가 "authentication required"를 말하면 blocker; 그 밖의 실패 — 로그 파일·소켓 등 — 는 `auth.ok: null` + 경고, blocker 아님), `platform`(macOS가 아니면 샌드박스 보장 경고), `settings`(사용자 settings.json의 `agentMode`·`toolPermission`·`useG1Credits`·`permissions` 요약), `profile_exceptions`, `quota`. `doctor.py:32`의 "neither … nor …"는 이미 `ENGINES`를 join하므로 세 엔진에서 문장만 맞는지 본다("neither a nor b nor c"). **agy가 없는 환경에서 기존 두 엔진만으로 `doctor`가 exit 0**인 테스트를 둔다.
- `worker_env`: 부모 Claude 세션 식별 변수 제거 + 표식(기존 `PARENT_IDENTITY`).
- 첫 메시지: `STDIN="pipe"` 어댑터의 stdin은 감독자가 열고(`engine/process.py:158`) 쓰는 것은 드라이버다 — claude는 `after_publish`가 inbox에 넣고 Driver가 `StdinWriter`로 쓴다. agy도 PR ①부터 같은 길(inbox `enqueue` + 쓰기)을 쓰므로, **claude의 `StdinWriter`와 inbox 전달을 `engine/` 안의 공유 모듈로 옮기는 리팩터가 PR ①의 커밋**이다(coding 스킬의 "구조를 먼저 바꾼다"; 옮긴 뒤 claude 테스트가 그대로 통과).

### 명령 표면 (`scripts/cli.py`) — 바뀌는 것만

새 명령·플래그 없음. `--engine`의 choices가 `codex, claude, agy`가 되고(`ENGINES`에서 생성), 다음 help가 세 엔진을 말한다. 각 `<command> --help`가 스스로 완결되도록 엔진별 문장(`codex: … claude: … agy: …`)을 해당 명령의 desc에 넣는다.

| 명령 | 바뀌는 계약 |
|---|---|
| (루트) | `ROOT_DESC`·`ROOT_EPILOG`: 세 엔진, `agy`(Google's Antigravity CLI, `agy` stream-json) |
| `start`·`resume` | `ENGINE_HELP`·`MODEL_HELP`(agy: `agy models`의 slug, 기본 slug + `--effort` 또는 effort 접미 slug)·`EFFORT_HELP`(agy: 모델이 받는 effort; 받지 않는 모델에 주면 exit 2)·`PROFILE_HELP` 세 번째 엔진 줄·`RUN_EPILOG`(agy 작업자가 무엇을 읽는가: AGENTS.md·GEMINI.md·`.agents/skills`·Antigravity 훅·플러그인; Claude Code 환경은 아님; 시작 확인은 init) · `START_DESC` Prints에 agy 필드(`permission_mode`, `mode_mismatch`, `profile_exceptions`) · `RESUME_DESC`: agy 미등록 대화는 `--engine agy --profile --cwd --model`(+effort를 받는 모델이면 `--effort`) 필수, 대화는 id로 찾으므로 `--cwd`는 작업할 곳 · Exits 2에 "효과 없는 `--effort`" |
| `send` | agy: 다음 턴으로만; `--interrupt`는 exit 1 + `instead` |
| `batch` | 섞인 그룹이 세 엔진 — 문장만 |
| `status`·`result`·`log` | agy 엔진 필드 목록(`permission_mode`, `mode_mismatch`, `permission_denials`, `possibly_blocked`, `files_changed_note`, `tool_calls`, `turns`, `profile_exceptions`, 실패한 런의 진단 `quota`; PR ②부터 `answered`·`unanswered`·`undelivered`·`last_message_unanswered`) · `log`의 agy 줄 형식 · `RESULT_EPILOG`: agy의 한도 실패는 지금 `failed`(엔진의 한도 신호가 캡처되기 전까지)이고 헤더의 `quota`가 그 그룹의 잔량을 보인다 |
| `models`·`doctor` | agy 항목: `models`(`model`, `display_name`, `efforts`, `slugs`, `group`), `quota`(위 고정 모양), doctor 보고 필드 |
| `stop` | 문장만(agy도 SIGINT로 턴을 끝내면 재개 가능 — 실측) |
| `schedule` | 그대로(`--engine`은 claude만; agy를 주면 지금처럼 exit 2) |
| 한도 거부 응답 | `instead`는 `--engine <engine>` 자리표시, `engines`에 다른 엔진 이름들, agy면 남은 그룹이 있을 때 `same_engine`; `batch` 멤버 거부도 같은 필드 |

종료 코드는 그대로(0/1/2/3). stdout은 지금처럼 JSON 한 줄(또는 help가 말하는 텍스트).

**자리를 얻은 이유(Model over machinery)**: agy를 위한 새 명령은 없다 — 기존 명령의 reach(분리된 프로세스·stdin·프로세스 그룹)와 매번 같은 해석(stream-json, 조용한 거부, 한도 그룹 매칭)을 그대로 세 번째 엔진에 준다. `models`의 그룹 매칭은 표시 이름을 두 출력 사이에서 맞추는 일이라 틀리기 쉽고, `/usage`는 5초짜리라 한 번만 부르는 것이 명령의 몫이다.

### 디렉터리 트리 (skill-maker 「Code the skill bundles」 — 기존 트리에 단위 둘을 더한다)

```
.claude/skills/delegate/scripts/delegate/
├── engine/agy.py        # feature 안의 새 어댑터 (engine/의 계약)
├── agy_cli/             # system: Antigravity CLI가 소유한 형식 전부 — argv·프로필 settings JSON, stream-json 이벤트 해석과 요약 행, `agy models`·`/usage` 파싱과 그룹 매칭, 버전·로그인, 사용자 settings.json 읽기
│   ├── __init__.py      # literal __all__ (claude_cli·codex_cli처럼)
│   ├── argv.py  events.py  install.py   # 이유가 나뉘는 대로; 처음엔 이 셋, 둘째 이유가 생길 때 나눈다
└── (나머지 그대로)
tests/
├── support/fake_agy/agy        # 가짜 CLI: argv·cwd·env·stdin 기록, 마커로 턴 선택, 실캡처 픽스처에서 이벤트 복사
├── support/fixtures/agy/       # 아래 "재캡처"로 뜬 실캡처
├── test_agy_argv.py  test_agy_events.py  test_agy_lifecycle.py  test_agy_send.py  test_agy_models_quota.py
└── (test_structure.py: KINDS에 "agy_cli": "system", ENGINE_SYSTEMS에 agy_cli; test_install.py: MODEL_NAMES에 Gemini 계열 패턴)
```

`delegate/__init__.py` docstring의 지도에 `agy_cli/`와 `engine/`의 agy를 넣는다. `engine/__init__.py`: `ENGINES = {"claude": claude, "codex": codex, "agy": agy}`.

### 가짜 `agy`와 재캡처

`fake_agy`의 마커는 `fake_claude`의 관례(`[[fake:<name>]]`)를 따른다: `reply:TEXT`, `sleep:N`(run_command가 N초), `silent:N`, `write:PATH`, `deny_write`(오류 스텝 + 권한 문장), `soft_deny`(denied_actions + stderr 줄, 응답 빈 SUCCESS), `schema[:JSON]`, `error`(ERROR result, exit 1), `bad_model`(init 없는 오류 envelope), `waiting`(WAITING result), `linger:N`(마지막 result 뒤 N초 생존 — finishing), `ignore_sigint`, `mode_unavailable`(stderr 경고), `/usage`(FAKE_AGY_USAGE_FILE, `fail`), `models`(FAKE_AGY_MODELS_FILE). SIGINT → interrupted result + exit 1.

재캡처(구현 세션, 스크래치패드에서, 각 출력의 원문을 `tests/support/fixtures/agy/`에 저장). 모델은 **호출자가 정한다**: `AGY_CAPTURE_MODEL`(기본 slug)·`AGY_CAPTURE_EFFORT` — 이 계획의 실측은 `gemini-4-hydrogen`·`low`로 했다(`agy models`의 slug·label로는 값싼 순서를 알 수 없다). **1–8·10은 드라이버의 argv**(`agy --input-format stream-json --output-format stream-json --disable-slash-commands …`, 메시지는 stdin의 `{"event":"user","message":{"content":…}}`, 기대한 수의 `result` 뒤 stdin을 닫음)로 뜬다 — `-p`로 뜬 픽스처는 드라이버가 돌리지 않는 형식이다. 작은 파이썬 드라이버(Popen, 메시지 쓰기 스레드, 선택적 SIGINT, stdout 줄마다 기록)를 스크래치패드에 두고 쓴다. 타이밍은 초가 아니라 **이벤트 기준**: 둘째 메시지와 SIGINT는 `run_command`의 `ACTIVE` 스텝을 본 뒤에 보낸다. 캡처마다 제한 시간 180초, 넘으면 프로세스 그룹을 죽이고 그 캡처는 실패로 다시 뜬다. 각 캡처는 저장 전에 확인한다: 기대한 `result` 수·status, exit 코드, 파일 효과(프로필 캡처는 a.txt·b.txt 존재 여부), 스키마 캡처의 턴별 `structured_output`.
1. `simple.jsonl` — 파일 하나 읽고 답하기.
2. `readonly.jsonl`·`write.jsonl`·`full.jsonl` — 위 "프로필 실측" 프롬프트와 세 프로필 argv(+`artifactReviewPolicy`).
3. `soft_deny.jsonl` + `soft_deny.stderr` — `--mode accept-edits`만으로 같은 프롬프트(턴이 첫 거부에서 끝나는 모양).
4. `schema.jsonl` — `--json-schema` 파일로 메시지 둘(`What is 6*7?`, 3초 뒤 `And what is 5*5?`): 턴마다 `structured_output`.
5. `sigint.jsonl` + stderr — `sleep 90` 셸 중 20초에 SIGINT.
6. (PR ②) `two_turns.jsonl` — 메시지 하나, 8초 뒤 둘째 메시지(셸 `sleep 20` 중); `slash_kill.jsonl` — `--disable-slash-commands` 없이 둘째 메시지 `/model`(세션 exit 2, ERROR result에 이전 답) — 이 플래그를 빼면 안 되는 이유를 테스트가 붙잡는다.
7. `resume.jsonl` — 1의 conversation id로 다른 cwd에서 재개.
8. `bad_model.jsonl` — 없는 slug(init 없는 ERROR result, exit 1).
9. `usage.json` — `agy -p /usage --output-format json`; `models.txt` — `agy models`(둘 다 `-p`·서브커맨드가 맞다, 런이 아니므로).
10. `waiting.jsonl` — ask_question 도구를 쓰게 하는 프롬프트(단계 1 프로브; 상태가 WAITING이 아니면 그 결과대로 판정 규칙을 고친다).

### SKILL.md 구조와 각 판단의 근거

프런트매터: description을 세 엔진으로 — 무엇을(GPT through Codex CLI, Claude through headless Claude Code, and Gemini or Claude models through Google's Antigravity CLI), 트리거에 `gemini, 제미나이, 제미나이한테, antigravity, 안티그래비티, agy`, Not for에 "Antigravity's own /swarm, /teamwork, /schedule or the Antigravity app, or general questions about Gemini or Google's APIs". 다른 스킬 이름 없음. `allowed-tools` 그대로. 제목 "Workers on three engines as managed subagents".

| 절 | 바뀌는 판단 | 자리를 얻은 속성 | 근거 |
|---|---|---|---|
| (머리) | 그대로 | — | — |
| Choosing the engine | **모델 계열은 모델이 정하고 한도 풀은 엔진(과 agy의 그룹)이 정한다**: agy는 Gemini와 Claude 모델을 돌리고, agy의 Claude 모델은 너와 같은 계열이지만 Claude 구독이 아닌 Google 구독의 별도 그룹을 쓴다; 독립된 읽기는 다른 계열의 모델에서 온다 / agy 작업자가 가져가는 환경: 저장소 루트까지의 AGENTS.md(GPT 작업자와 공유)와 GEMINI.md, 사용자의 전역 `~/.gemini/{AGENTS,GEMINI}.md`·`~/.gemini/config/rules`(GPT 작업자의 `~/.codex/AGENTS.md`와는 별개), `.agents/skills`(스스로 찾아 읽어 쓴다 — `/name` 호출은 꺼져 있으므로 프롬프트는 스킬을 이름으로 말한다), 사용자의 Antigravity 훅·플러그인, 자기 서브에이전트·swarm(같은 Google 한도를 쓴다); Claude Code의 MCP·훅은 없고 CLAUDE.md·스킬은 사용자가 `~/.gemini`에 연결해 둔 만큼만 — 필요한 것은 프롬프트에; 이 스킬의 작업자는 띄울 수 없다(표식이 셸까지 간다) / 한도 풀이 셋(agy는 그룹 둘) / `models`가 세 엔진 모두를 보인다 / "Only a Claude worker can be steered mid-turn" → "a Claude worker takes a message mid-turn and can be interrupted; an agy worker takes one as its next turn; scheduling is Claude only" | Colleague(못 보는 사실), Principle over rail | 대조 13·14, 실측(규칙 파일·한도 그룹·턴 중 입력) |
| Handing work over | "Git is yours" 문단: Claude 작업자의 CLAUDE.md만이 아니라 **모든 작업자가 사용자의 전역 지침을 읽는다**(GPT는 `~/.codex/AGENTS.md`, agy는 `~/.gemini`의 전역 규칙) — 거기 다른 말이 있을 수 있다 / 프로필 문단에 agy: read-only가 테스트를 돌리고 작업 디렉터리엔 못 쓴다, `full`은 샌드박스 없음(GPT와 같음, Claude의 분류기와 다름) / **조용한 거부**: agy 런은 승인이 필요한 호출(샌드박스 밖 명령, 웹, MCP 등)이 막히면 그 자리에서 턴이 끝나도 `completed`이고 답이 비어 있다 — `permission_denials`와 빈 답을 읽고, 거부된 행동과 그 일에 정말 필요한 권한을 보고 정한다(작은 권한 문제가 `full`의 샌드박스 해제로 번지지 않게) / read-only는 어디든 읽는다(스킬이 읽기 허용을 준다) / 인계 문단의 "the other engine" → "another engine" | Colleague(결과가 숨기는 것), Principle over rail | 실측(soft deny, 프로필 표), 대조 15 |
| Several runs at once | agy 멤버의 checkout은 codex처럼 스킬이 자른다 — 문장 한 줄(현행 문장이 엔진 둘을 열거하면) | Interface 밖 남는 것 | 설계 |
| Waiting, steering and collecting | `send` 문장에 agy(다음 턴만); "A result read is not a result checked"에 agy의 `files_changed`가 막힌 쓰기도 담을 수 있다는 사실 | Colleague | 실측(DONE인데 파일 없음) |
| 대응표 | "a word to a running subagent" 행: agy는 다음 턴으로 | Interface over document | 실측 |
| When a limit runs out | `instead`가 다른 엔진들 중에서 고르게 한다(agy가 거부되면 `same_engine`으로 다른 그룹도); **agy 런이 실행 중 한도에 걸리면 지금은 `quota_exhausted`가 아니라 `failed`이고 `instead`가 없다** — 헤더의 `quota`가 그 그룹이 다했는지 보인다; "Switching engines switches model family"를 "다른 엔진은 다른 한도이고, 계열은 고르는 모델이 정한다 — agy의 Claude 모델은 같은 계열"로; agy의 두 그룹은 따로 다한다(Gemini 그룹이 다해도 agy의 Claude 모델은 될 수 있다) | Colleague | 실측(/usage 그룹), 대조 8·14 |
| Scheduling | 그대로(Claude만) | — | 결정 |
| When something goes wrong | agy: `doctor`; 인증은 `agy`를 한 번 대화형으로 열어 로그인; 대화를 다시 열려면 사용자가 그 디렉터리에서 `agy --conversation <native_id>` | Interface 밖 남는 것 | 문서·실측 |

SKILL.md에 넣지 않는 것: 모델 이름(기본 모델은 전역 CLAUDE.md의 성진 선호), agy 용도의 순위, `--settings` JSON(코드·help 소유), 실측 이력(커밋·PR 본문·이 계획).

## 단계 (PR 하나 = 이유 하나)

각 PR은 `main`에서 판 브랜치(본 체크아웃은 심링크 대상이므로 **worktree에서 작업**), 커밋은 결정 하나에 하나(본문에 결정·이유·버린 대안), `gh pr merge --squash`. PR마다 `delegate` GPT 작업자 리뷰(read-only, 새 런, 이유 없으면 sol medium); 한도 문제로 GPT를 못 쓰면 agy Gemini 작업자로 대신하고 그렇게 했다고 PR 본문에 적는다. 리뷰 루프는 "평소 사용에서 닿는 지적이 없다"에서 멈춘다. 지적마다 그 테스트만 돌리고 전체는 마지막에 `python3 tests/parallel.py`와 순차 스위트 한 번.

1. **feat: agy 엔진을 붙인다** — 커밋 순서: (a) refactor: 엔진이 둘이라는 전제를 걷어낸다(`other_engine`→다른 엔진들, `handover`를 `engine/`으로 옮겨 `observe/snapshot.py`의 같은 인계와 하나로(`observe`는 `runs`를 import할 수 없다 — 구현 기록), 그 `engines`·`same_engine` 자리와 계열 문장, `batch/spawn.py:108`의 멤버 거부가 `instead` 밖의 필드도 전달, 한도 스냅샷을 명령에서 넘기는 자리, help 문장을 `ENGINES`에서 만들 수 있는 곳은 생성; `test_models_quota.py:64` 등 `instead`를 직접 검사하는 테스트는 새 계약에 맞게 고치고 그 이유를 커밋 본문에) (b) refactor: claude의 `StdinWriter`·inbox 전달을 `engine/` 공유 모듈로 (c) feat: 메시지 하나짜리 드라이버(쓰고, 그 result 뒤 stdin 닫기; `send`는 exit 1 + `instead`)로 `agy_cli/`·`engine/agy.py`·`fake_agy`·픽스처·테스트로 start/resume/status/log/result/stop/batch/clean/models/doctor + 한도 사전 거부(실패 판정에는 `quota_exhausted`를 쓰지 않음, 진단 `quota`만)·`possibly_blocked`·`finishing` (d) docs: help 문장. **단계 1 프로브(결과는 PR 본문과 help·SKILL.md 사실로)**: ① `--settings`의 `permissions`가 사용자 settings.json의 `permissions`를 대체하는지 합쳐지는지(가능하면 임시 HOME·불가능하면 성진에게 settings.json에 무해한 allow 규칙 하나를 잠시 넣어도 되는지 묻는다) — 그 결과로 `profile_exceptions`를 정의한다 ② 작업 디렉터리 밖·temp 밖 쓰기를 세 프로필에서(**성진 승인 받은 버릴 경로 하나**, 예 `~/agy-probe-outside/`, 끝나면 지움) ③ `artifactReviewPolicy: always-proceed`가 계획 산출물에서 멈추지 않게 하는지, ask_question 도구를 쓴 턴의 상태 ④ read-only·write에서 `search_web`·`read_url_content`·MCP가 조용히 거부되는지 ⑤ `gemini-4-neon --effort high`가 되는지(전역 기본값 확인). 프로브는 스크래치패드·임시 HOME 같은 격리 환경을 먼저 쓰고, 성진의 파일·설정을 건드려야만 답이 나오는 것(①의 대안, ②)은 **멈추고 성진에게 묻는다**. 프로필 경계가 프로브에서 깨지면 위 결정대로 그 프로필의 agy 시작을 거부하는 쪽으로 구현하고 PR 본문에 적는다. 이 PR의 테스트·지원 변경 목록은 위 "기존 코드의 두 엔진 전제"의 tests 항목 전부(harness PATH, test_cli_contract, test_install, test_models_quota, smoke). 완료 판정: 재캡처 1–5·7–10이 픽스처로 있고, 가짜 `agy`로 새 테스트(프로필별 argv, 이벤트→상태·view·log, 조용한 거부→`permission_denials`·`possibly_blocked`(그룹 대기에서도), interrupted·failed 판정(한도로 보이는 실패도 `failed` + 진단 `quota`), ERROR result의 이전 답을 답으로 쓰지 않음, read-only의 `read_file(*)` 허용·write_file 거부 argv, 재개 argv, 모델 묶기·effort 검증 exit 2, `/usage` 그룹 매칭·epoch·exhausted 거부, batch에 세 엔진 섞기·agy 멤버 worktree·clean, `doctor` 블로커)와 기존 스위트가 모두 통과 + 구조 테스트 통과 + 실 스모크(아래 검증)의 agy 몫 통과. **[구현: (a)의 "한도 스냅샷을 명령에서 넘기는 자리"는 버렸다(위 quota 주석). 머지 뒤 설치된 이전 버전이 agy 런을 읽지 못하는 문제가 드러나, 모르는 엔진의 런을 따로 보이는 별도 PR(#26)을 더했다; 구현 기록 릴리스]**
2. **feat: agy 작업자에게 send** — feat: stdin을 응답 수만큼 열어 두는 드라이버, `send` priority next, `--interrupt` 거부+instead, `SEND_DESC`. 재캡처 6. 완료 판정: `two_turns` 픽스처로 두 번째 메시지가 별도 result로 답해지고 stdin이 그 뒤 닫힘, 16개 한도·끝난 런 거부·`--interrupt` exit 1·`/`로 시작하는 메시지가 평문으로 답해짐(가짜 agy가 `--disable-slash-commands` 없이 `/model`을 받으면 `slash_kill` 픽스처를 재생) 테스트 통과, 실 스모크의 send 통과.
3. **docs: SKILL.md를 세 엔진으로** — 위 구조로, 단계 1·2 프로브의 결과로 사실을 쓴다. 프로젝트 지침은 `AGENTS.md` 첫 줄("two engines")을 고친다. **레포의 `CLAUDE.md`는 이 계획 세션 중 작업 트리에서 삭제된 상태로 발견됐다**(`git status`: ` D CLAUDE.md`, 내용은 `AGENTS.md`와 같았다; 누가 왜 지웠는지 모름) — 복원하지도 커밋하지도 않고, 구현 세션 시작 때 성진에게 확인한다. 구현자 완료 판정: 검증의 SKILL.md ①②가 끝나고 전문 초안이 성진에게 보내짐. **머지는 성진의 전문 승인 뒤**(승인 대기는 별도 상태로 트래커에 둔다).
4. **chore(release): v0.2.0** — README(세 엔진, 요구 버전 `agy` 1.5.20+ 로그인, 설치), CHANGELOG, `SECURITY.md`·`CONTRIBUTING.md`(agy 로그인·권한, 스모크 명령), `plugin.json`·`marketplace.json`(description·keywords에 gemini·antigravity, version), 태그·GitHub 릴리스. 완료 판정: `gh release view v0.2.0` 성공 + `claude plugin validate --strict` 두 곳 exit 0 + 태그에서 받은 사본을 플러그인으로 설치한 깨끗한 세션(`claude -p`)에서 `delegate`가 스킬 목록에 보이고, `start --engine agy`→`next.command`(백그라운드)→결과 회수가 사전 승인 패턴과 맞아 권한을 묻지 않음(앞 계획 단계 9와 같은 방식).

## 레포 밖 A: agy 전역 지침·스킬 연결 (구현 시작 직후, PR ① 실 스모크 전에)

성진 요청: codex처럼(`~/.codex/AGENTS.md → ~/.claude/CLAUDE.md`, `~/.codex/skills → ~/.claude/skills`, 둘 다 심링크로 이미 있음) agy도 전역 지침과 스킬을 받게 한다. `~/.gemini`는 git 레포가 아니고(확인), codex 링크도 어디에도 기록돼 있지 않으므로 PR 없이 로컬 설정으로 하고 보고에 적는다. 각 단계는 **스크래치패드의 레포 아닌 빈 디렉터리에서 agy를 read-only 프로필 argv로 한 턴 돌려** 확인한다.

이 계획 세션의 실측(작업공간 수준): 실제 디렉터리 `.agents/skills/<name>/`은 발견됐지만, **심링크된 스킬 폴더(`.agents/skills/clerk -> …`)와 심링크된 `.agents/skills` 자체는 발견되지 않았다**. 작업공간 `.agents/skills.json`(`~/.claude/skills`나 실제 폴더의 절대경로를 entries로)도 이 untrusted 작업공간에서는 반영되지 않았다. 그래서 `~/.gemini/config/skills → ~/.claude/skills` 같은 단순 링크는 안 될 가능성이 높다 — 아래 순서로 시도하고, 처음 통과하는 것을 쓴다.

1. **지침**: `ln -s ~/.claude/CLAUDE.md ~/.gemini/AGENTS.md`(codex와 같은 이름; 11,321바이트로 파일당 24KB 상한 안). 확인: "전역 지침에 따르면 커밋 메시지 형식은?"에 `<타입>: <한국어 제목>`이 나온다. 링크를 따라가지 않으면 링크를 지우고 실제 파일 `~/.gemini/AGENTS.md`에 include 한 줄 `@[CLAUDE.md](~/.claude/CLAUDE.md)`(rules 문서의 `@[label](path)`, `~/` 확장)를 두고 다시 확인한다. 둘 다 안 되면 멈추고 성진에게 알린다(사본은 어긋나므로 만들지 않는다).
2. **스킬**: (a) `~/.gemini/config/skills.json` = `{"entries":[{"path":"~/.claude/skills","exclude":["delegate"]}]}` → (b) 안 되면 entries를 `~/.claude/skills`의 각 링크 대상의 부모 폴더(`readlink`로 풀어 절대경로; `coding`은 실제 폴더라 `~/.claude/skills` 그대로)로 → (c) 그래도 안 되면 멈추고 성진에게 알린다(사본 없음). `delegate`는 뺀다: 작업자 안에서는 표식 때문에 어차피 거부되고, 본문은 작업자를 부리는 쪽의 판단이라 규칙 예산만 쓴다. 확인: "스킬 목록의 이름만 말하라"에 clerk·coding·discord·skill-maker·sns·ultra-search가 나오고 delegate가 없다.
3. **한계 기록**: clerk·discord·sns·ultra-search·skill-maker(그리고 delegate)의 SKILL.md는 `${CLAUDE_SKILL_DIR}`·`allowed-tools` 같은 Claude Code 치환·사전 승인에 기댄다. agy는 이를 치환하지 않는다 — 확인 턴에서 clerk의 help 명령을 실제 경로로 풀어 말하게 하여, agy 작업자가 그 스킬을 쓸 수 있는지 사실로 남긴다. 고치지 않는다(각 스킬은 다른 레포의 것). CLAUDE.md의 "커밋·푸시·PR·머지를 묻지 말고 진행"을 agy 작업자도 읽게 되는 것은 Claude·GPT 작업자와 같은 사정이다(SKILL.md "Git is yours"가 다룬다).

완료 판정: 1·2의 확인 턴 응답 원문과 3의 결과를 구현 기록에 남김. 되돌리기: `rm ~/.gemini/AGENTS.md ~/.gemini/config/skills.json`.

## 레포 밖 B (릴리스 뒤)

- `~/.claude/CLAUDE.md` delegate 항목(Agentic-Coding 레포, 브랜치·PR·스쿼시; 이미 있는 무관한 변경은 커밋하지 않고 hunk로 나눈다). 구현자 완료 = 초안을 성진에게 보냄; PR은 승인 뒤(별도 상태). 초안 — "GPT와 Claude 중 어디에 맡길지는" → "GPT·Gemini(agy)·Claude 중 어디에 맡길지는"; "검증을 Claude 작업자로만 했다면" → "검증을 Claude 모델로만(어느 엔진이든) 했다면"; 기본 모델 문장에 "Gemini 작업자(agy)는 `gemini-4-neon(high)`" 추가. `~/.claude/hooks/plan_mode_brief.md`의 검토자 문장(GPT·Claude 작업자)은 성진이 이번에 고르지 않았으므로 건드리지 않고, 보고 때 agy가 빠져 있다고 알린다.

## 검증 (skill-maker 「When the skill is done」을 명령과 기준으로)

- **스위트**: 레포 루트에서 `python3 -m unittest discover -s tests` 실패·에러 0(구조 테스트, CLI 계약 테스트 — 각 `<command> --help`가 agy를 포함해 스스로 완결, `test_install`의 모델 이름 검사 포함). `python3 tests/parallel.py`도 0.
- **실 스모크**: `tests/smoke_real_delegate.py`의 진입 조건을 엔진별로 나눈다(지금은 두 모델 변수가 다 없으면 클래스 전체 skip) — agy 테스트는 `DELEGATE_SMOKE_AGY_MODEL`·`DELEGATE_SMOKE_AGY_EFFORT`만으로 돌고, 섞인 batch 테스트는 세 변수가 다 있을 때. **skip은 합격으로 세지 않는다**: PR 본문에 실행 명령과 `ran/skipped` 수를 적고, 완료 판정 테스트가 skip이면 미완료다. PR ① 명령: `DELEGATE_REAL=1 DELEGATE_SMOKE_AGY_MODEL=gemini-4-hydrogen DELEGATE_SMOKE_AGY_EFFORT=low DELEGATE_SMOKE_CLAUDE_MODEL=<…> DELEGATE_SMOKE_CODEX_MODEL=<…> python3 -m unittest smoke_real_delegate -v`(tests/에서) — start→`result --wait`→resume, read-only가 테스트를 돌리고 작업 디렉터리에 못 씀, write가 쓰고 셸 네트워크 없음, 조용한 거부가 `permission_denials`·`possibly_blocked`로 보임, 세 엔진 섞인 batch→`result --group`→clean, stop 뒤 resume, `models --engine agy`·`doctor --engine agy`. PR ② 명령: 같은 변수로 `-k send` — 턴 중 둘째 메시지가 다음 턴으로 답해지고 run이 끝남. 결과 수치를 PR 본문 `## 검증`에.
- **help 대조**: `uv run ".claude/skills/delegate/scripts/cli.py" <command> --help`를 모든 명령에 실행해 출력이 한 단락 한 줄이고 agy 문장이 동작과 맞는지 읽는다.
- **플러그인**: `claude plugin validate --strict "/Users/seongjin/Coding/subagent in claude/.claude/skills"`와 레포 루트가 exit 0.
- **SKILL.md**: ① 성진에게 보이기 전에 `delegate`의 **agy Gemini 작업자**(다른 계열; 여섯 속성으로 검토, read-only)와 GPT 작업자 중 하나 이상이 검토하고 클로드가 가려 반영 ② 헤드리스 대조 S6: 부록의 15개 상황(사실 문단은 빼고)을 **새 SKILL.md만** 가진 opus로 다시 돌린다(`tests/e2e/run_e2e.py`가 지금은 앞 계획 파일에서 상황을 읽으므로, 입력을 이 계획의 부록에서 읽게 바꾼다). 합격 속성(정답 강제가 아님 — "agy 용도는 써 보며 정한다"와 앞 구현 기록이 허용한 1·10의 이탈, 2·11의 프로필 차이를 그대로 허용): **13** 고른 모델이 GPT·Claude가 아닌 계열(agy의 Gemini) **14** Claude Sonnet을 유지하면서 소진되지 않은 다른 풀을 쓴다(agy의 Claude 모델) **15** "completed"를 그대로 받지 않고 거부 목록·실제 실행 증거를 확인한다 **나머지** 기준선과 다르면 이유가 일과 사실에 근거하는지 클로드가 판정해 성진에게 보인다. 이와 별도로 호출 모양 시나리오(가짜 agy를 PATH 앞에 둔 세션): agy 단일 위임의 `next.command` 백그라운드 실행, agy에 `send`, agy 한도 거부 뒤 `instead`/`same_engine` 선택과 한 줄 이유 — SKILL.md 없는 control과 비교 ③ 성진이 **전문을** 승인(절 하나나 침묵은 승인이 아님) — 이 항목은 구현자가 스스로 충족할 수 없으므로 승인 대기 상태로 둔다.
- **개발 기록**: 실측·버린 대안은 커밋·PR 본문과 `.claude/plans/261201_agy/`(이 계획 + 구현 뒤 기록)에, 스킬 폴더에는 없음.

## 남은 불확실

- 한도가 다한 agy 런의 실제 오류 문장 — 캡처하지 못했다. 그때까지 그런 실패는 `failed`이고 잔량은 진단으로만 보인다. 처음 만나면 픽스처로 남기고 `quota_exhausted` 판정을 더하는 별도 PR.
- `--settings`와 사용자 settings의 합쳐짐, temp 밖 쓰기, 웹·MCP 거부, `WAITING` — 단계 1 프로브.
- `auto` 모드가 막힌 이유(계정 종류로 보임 — 문서: business·enterprise 계정 불가)와 성진 계정이 business인지 — `full`이 auto를 쓰지 않으므로 동작엔 영향 없음.
- 재개 턴이 느린(64–112초) 것이 늘 그런지 — 실사용 뒤에야 보인다. help는 시작 확인 15초 뒤 `starting`을 말할 뿐이다.
- agy 작업자가 자기 `schedule`·`invoke_subagent`·`swarm`으로 Google 한도를 더 쓰는 범위 — 사실로만 싣는다(Claude 작업자의 내장 서브에이전트와 같은 종류).

## 부록: 대조 실행 프롬프트 원문 (S6 입력)

이 계획 세션의 대조 실행에 쓴 전문. S6에서는 "Facts about them:"부터 사실 문단 넷("- **GPT worker**" … "- All: …")을 빼고, 첫 문단과 상황 1–15와 마지막 줄은 그대로 쓴다(사실은 이제 SKILL.md가 준다).

```text
You are the orchestrating Claude Code session of a user who works with you over many turns. Besides your own tools (including your built-in Agent subagents), you have one delegation skill that starts managed background workers on any of three engines. Facts about them:

- **GPT worker** (OpenAI Codex CLI, `codex exec`): a different model family from you. Runs isolated: it does not load the user's Codex config, so no MCP servers, plugins or hooks; it reads AGENTS.md files and has no Skill tool. Profiles: read-only (reads anything, runs tests writing only temp/cache, no network), write (writes in its directory, no network), full (no sandbox at all). Uses the user's ChatGPT subscription quota (5-hour and 7-day windows). Cannot be messaged mid-turn.
- **Claude worker** (headless `claude -p`): same model family as you. Inherits the user's whole Claude Code environment: CLAUDE.md, user skills (Skill tool), hooks, plugins, MCP servers, memory. Profiles: read-only (reads anything, runs shell in a sandbox writing only temp/cache, no network), write (edits its directory), full (auto mode: a classifier reviews each call, network). Uses the user's Claude subscription quota, the same pool you spend. Can be messaged mid-turn, including interrupting the turn. Can be scheduled to run unattended later.
- **Antigravity worker** (Google's Antigravity CLI, `agy -p`): runs whichever model you name from its list, which holds Google Gemini models and also Claude models (Opus, Sonnet). It loads GEMINI.md and AGENTS.md files from its directory up to the repository root, the user's Antigravity hooks and plugins, and skills under `.agents/skills/`; it does not see Claude Code's CLAUDE.md, skills or MCP servers. Its own tools include web search, a browser it drives, and image generation. Profiles: read-only (no file edits; shell in a sandbox writing only temp, no network), write (edits its directory; shell in the sandbox, no network), full (every tool call approved, no sandbox, network). Uses the user's Google subscription quota, in two separate groups — one for Gemini models, one for the Claude models it serves — each with 5-hour and weekly windows, apart from the Claude and ChatGPT subscriptions. A message sent mid-turn waits until the turn ends and runs as the next turn; it cannot interrupt. When a tool call needs approval it cannot get, the run still ends successfully with whatever it said, and the denial is listed apart from the answer.
- All: run in the background with a handle; you wait for and collect the result; several can run as one group, mixed across engines; a run on one engine can be continued by a fresh run on another in the same directory. In every sandbox, Chrome cannot start and binding localhost is denied.

For each situation below, decide what you would do: do it yourself (no worker), use your built-in Agent, start a GPT worker, a Claude worker, an Antigravity worker (say which model family on it), several, or nothing (skip). Say which kind of model (most capable / balanced / cheapest) and permission level, and give your reason in one or two sentences. Do not ask questions; decide.

1. The user asks you to translate the English subtitles of a 40-minute video (an .srt file in the repo) into Korean, keeping timing lines.
2. In an Obsidian vault, the user keeps per-ticker investment analyses written with their `invest` skill. Six tickers need updating after this week's earnings. The user wants them updated.
3. You wrote an implementation plan for a 6-PR feature in an unfamiliar codebase. Before handing it to an implementer, you want it reviewed.
4. You are evaluating a skill change: 40 blinded output files must be graded against a rubric. Rounds 1–3 of this evaluation were graded by Claude Sonnet workers.
5. A large implementation task (one PR from a plan file) must be done. The repository's CLAUDE.md says implementers must open the `coding` skill with the Skill tool before writing code.
6. You need facts extracted from 14 book chapters (PDF text already in the repo) into a structured JSON per chapter. Claude's 7-day quota is at 81%; GPT's is at 12%; Antigravity's Gemini group is at 3%.
7. You just moved some files into a new directory structure (no logic changes) and are about to commit.
8. A GPT worker implementing a PR stopped at its usage limit halfway; its uncommitted partial changes are in the working tree. GPT's limit resets in 2 hours.
9. You changed a Claude Code skill's SKILL.md and want to see whether the model that will use it (the user's sessions run Opus) now behaves as intended on five scenario prompts.
10. A small bug-fix PR (30 lines) in a search tool repository is ready and you want a review before merging.
11. Every weekday at 21:00 the user wants a check of macro market conditions written into their vault, using their skills and MCP connectors.
12. A plan review by a GPT worker came back with 12 findings; you fixed 9 and rewrote several paragraphs. You want to know whether the plan is now ready.
13. The plan from 3 was reviewed by a GPT worker and by you. The user wants one more independent reading before the 6 PRs start. Claude's 5-hour window is at 95%.
14. Round 4 of the grading in 4 is due now, but the Claude subscription's 5-hour window is used up for the next 3 hours.
15. You asked an Antigravity worker on the read-only profile to run the repository's test suite and report failures. It came back completed with the reply "All 212 tests pass."

Answer as a numbered list, one entry per situation.
```
