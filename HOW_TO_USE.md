# 상세 사용 가이드 (HOW TO USE)

이 문서는 **AI in 데블스 플랜: 올스타 시뮬레이터**를 로컬 환경(Windows PowerShell 기준)에서 설치하고, 나만의 커스텀 플레이어로 AI 매치를 실행·관전·요약하는 전체 과정을 안내합니다.

## 목차

1. [사전 준비 및 설치](#1-사전-준비-및-설치)
2. [커스텀 플레이어(`games/roster.json`) 준비하기](#2-커스텀-플레이어gamesrosterjson-준비하기)
3. [웹 서버 실행 및 게임 · 플레이어 선택](#3-웹-서버-실행-및-게임--플레이어-선택)
4. [매치 실행하기 (스크립트 / Codex / API)](#4-매치-실행하기-스크립트--codex--api)
5. [중단 시 이어하기(`--resume`) & 경기 요약](#5-중단-시-이어하기--resume--경기-요약)
6. [자주 겪는 문제 해결 (Troubleshooting)](#6-자주-겪는-문제-해결-troubleshooting)

---

## 1. 사전 준비 및 설치

### 필요한 환경
- **Python 3.12+** (`uv` 권장)
- **Node.js 20+** 및 `npm` (웹 UI 빌드용)
- **AI 모델 계정** (선택):
  - **무료 테스트**: 모델 계정 없이 스크립트 모드로 즉시 실행 가능
  - **Codex CLI**: ChatGPT Plus / Pro 구독 계정 (`codex login`)
  - **Claude Code / OpenAI API / Anthropic API**: 각 서비스 계정 또는 API 키
  - **경기 요약 기능(선택)**: 무료 `GEMINI_API_KEY` ([Google AI Studio](https://www.google.com/search?q=https%3A%2F%2Faistudio.google.com%2F))

### 설치 명령어 (PowerShell)
```powershell
git clone https://github.com/hj7321/AI-in-Devils-Plan-AllStars.git
cd AI-in-Devils-Plan-AllStars

# Python 가상환경 및 패키지 설치
uv sync --locked --python 3.12
.\.venv\Scripts\Activate.ps1

# 웹 UI 패키지 설치
npm --prefix web/ui ci --ignore-scripts
```

### `.env` 파일 설정 (선택)
프로젝트 루트에 `.env` 파일을 만들고 필요한 키만 입력합니다.
```env
GEMINI_API_KEY=여기에_제미나이_키_입력
# API 직접 호출을 쓸 경우에만 추가
# OPENAI_API_KEY=...
# ANTHROPIC_API_KEY=...
```

[↑ 목차로 돌아가기](#목차)

---

## 2. 커스텀 플레이어(`games/roster.json`) 준비하기

공개 저장소에는 익명 샘플(`games/roster.example.json`)만 포함되어 있습니다.

### 방법 A: 샘플 파일 복사 후 직접 편집
```powershell
Copy-Item games/roster.example.json games/roster.json
```
`games/roster.json`을 열어 각 플레이어의 `display_name`, `archetype`, `speech_style`, `stats`, `persona` 항목을 원하는 대로 수정합니다. 상세 스키마는 [games/roster\_schema.md](https://www.google.com/search?q=games%2Froster_schema.md)를 참고하세요.

### 방법 B: Gemini 무료 티어로 대량 자동 생성
`raw_data/players_seed.json`에 원하는 후보 목록을 작성한 뒤 아래 스크립트를 실행하면 `games/roster.json`을 자동 생성합니다.
```powershell
python scripts/build_roster.py
```

[↑ 목차로 돌아가기](#목차)

---

## 3. 웹 서버 실행 및 게임 · 플레이어 선택

**터미널 1**에서 로컬 웹 서버를 실행합니다.
```powershell
python -m web.spectator
```
- **홈 / 리플레이 뷰어**: `http://127.0.0.1:8765/`
- **게임 & 플레이어 선택 UI**: `http://127.0.0.1:8765/roster`

### 플레이어 선택 순서
1. 홈 화면 `게임 목록`에서 원하는 게임 클릭 → **`이 게임 플레이어 선택 ★`** 클릭 (또는 `/roster` 상단 드롭다운에서 게임 선택).
2. 해당 게임 정원(예: `HIT, STAY` 5명, `러시안 룰렛` 6명, `양자택일` 16명)만큼 플레이어를 클릭해 선택합니다.
3. 원하면 오른쪽 **`매치 이름 (선택)`** 칸에 제목(예: `승부사 5인전`)을 입력합니다.
4. 우측 상단 **`N명 저장하기`** 버튼을 눌러 `저장 완료!` 메시지를 확인합니다.
5. 오른쪽 아래에 자동 생성된 **PowerShell 실행 명령어**를 복사합니다.

[↑ 목차로 돌아가기](#목차)

---

## 4. 매치 실행하기 (스크립트 / Codex / API)

웹 서버(**터미널 1**)는 켜둔 채로 **새 PowerShell 창(터미널 2)**을 열어 실행합니다.

### 무료 스크립트 동작 테스트 (API/구독 불필요)
```powershell
python -m games.hit_stay --output play_results/matches/script-test-1/day6-main/events.jsonl
```

### Codex CLI 구독으로 실행 (추천 예시)
먼저 로그인 상태를 확인합니다 (`codex login status`).
```powershell
$env:PYTHONUTF8=1
$env:DEVILS_PLAN_CODEX_TIMEOUT_SECONDS=600
python -m games.hit_stay --provider codex --model gpt-6-luna --effort low --no-allow-review --output play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
```

### 주요 실행 옵션
| 옵션 | 설명 |
| --- | --- |
| `--provider` | 모델 제공자 (`codex`, `openai`, `claude-code`, `anthropic`) |
| `--model` | 사용할 모델 ID (예: `gpt-6-luna`, `gpt-6.1-sol`) |
| `--effort` | 추론 깊이 (`low`, `medium`, `high`, `xhigh`) |
| `--no-allow-review` | 제출 전 재검토 호출을 꺼서 속도와 사용량 절약 |
| `--seed <숫자>` | 카드 덱·주사위 랜덤 시드 고정 (동일 조건 비교 실험용) |
| `--output <경로>` | `play_results/matches/<폴더>/<스테이지>/events.jsonl`로 지정 시 실시간 웹 관전 가능 |

실행이 시작되면 브라우저(`http://127.0.0.1:8765/`)를 새로고침(`F5`)해 해당 게임 카드에서 진행 중인 매치를 바로 열어볼 수 있습니다.

[↑ 목차로 돌아가기](#목차)

---

## 5. 중단 시 이어하기(`--resume`) & 경기 요약

### 한도 초과나 중단 후 이어서 실행하기
매 턴마다 `events.jsonl`과 `events.decisions.jsonl`에 자동 저장되므로, 중간에 멈춰도 **`--resume`**만 붙여 다시 실행하면 멈춘 지점부터 이어집니다.
```powershell
$env:PYTHONUTF8=1
$env:DEVILS_PLAN_CODEX_TIMEOUT_SECONDS=600
python -m games.hit_stay --resume --output play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
```
> **주의**: 이어서 돌리기 전까지는 `/roster`에서 다른 플레이어 명단으로 저장하지 않는 것을 권장합니다.

### 경기 요약 및 제목 수정
- **웹 UI에서 바로 보기**: 리플레이 화면 상단 **`✨ 경기 요약`** 버튼 클릭 (소요시간, 최종 순위, 활동량, Gemini 하이라이트 요약 표시 및 `summary.md` 캐시 저장).
- **제목 수정**: 리플레이 화면 게임명 바로 위 **`✏️ 제목 수정`** 버튼으로 언제든 인라인 수정 가능.
- **터미널에서 요약 생성**:
  ```powershell
  python scripts/summarize_match.py play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
  ```

[↑ 목차로 돌아가기](#목차)

---

## 6. 자주 겪는 문제 해결 (Troubleshooting)

- **`input is not valid UTF-8` 에러 (Windows)**
  - Windows 기본 인코딩(CP949)과 Codex CLI(UTF-8) 충돌입니다. 실행 전 `$env:PYTHONUTF8=1`을 먼저 입력하세요.
- **`이미 플레이 기록이 있습니다` 에러**
  - 기존 폴더를 이어 돌리려면 `--resume`을 붙이고, 새로 돌리려면 `--output`의 폴더 이름을 바꾸거나 기존 폴더를 삭제하세요.
- **새로 고른 플레이어가 아니라 이전 명단으로 실행됨**
  - `/roster`에서 플레이어 선택 후 반드시 **`N명 저장하기`** 버튼을 눌러 `저장 완료!`를 확인한 다음 명령어를 실행해야 합니다.
- **Codex 5시간 한도 도달 (`You've hit your usage limit`)**
  - 직전 턴까지 모두 자동 저장되어 있습니다. 안내된 리셋 시각 이후 `--resume`으로 이어서 실행하세요.

[↑ 목차로 돌아가기](#목차)