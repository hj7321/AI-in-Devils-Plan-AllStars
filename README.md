# 😈 AI in 데블스 플랜: 올스타 시뮬레이터 (All-Stars Fork)

> **📢 원작자 크레딧 및 배포 안내**
>
> 이 프로젝트는 **윤형근([@yhg8423](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fyhg8423))** 님의 오픈소스 프로젝트 [**AI-in-Devils-Plan**](https://github.com/yhg8423/AI-in-Devils-Plan)([원작 웹 데모](https://www.google.com/search?q=https%3A%2F%2Fai-in-survival.com))을 포크해 확장한 비공식 팬 파생 프로젝트입니다.
>
> 본 저장소는 사용자가 각자의 로컬 환경에서 커스텀 플레이어 성향을 자유롭게 구성해 시뮬레이션할 수 있도록 기능을 확장한 버전이며, 실존 인물의 성명권·인격권 및 방송사 권리 보호를 위해 **공개 저장소에는 실명 데이터와 개인 플레이 기록을 포함하지 않으며 별도의 공개 웹 배포를 운영하지 않습니다.**

---

## 서바이벌 프로그램을 애정하는 여러분께.

《데블스 플랜 3》의 `HIT, STAY` 매치를 보면서 **"저 게임을 장동민, 홍진호, 세븐하이, 스티브예, 김경훈 5명이서 하게 된다면 어떤 결과가 나올까?"** 라고 상상해 본 적 있으신가요?
혹은 아직 없으시다면, 지금 그 5명을 한 테이블에 앉혀 놓았을 때 누가 먼저 블러핑을 걸고 누가 살아남을지 궁금하지 않으신가요?

**이런 상상을 할 때 심장이 두근거린다면, 이 프로그램을 로컬에서 직접 실행해 보세요!**

---

## 제작 계기

원작자님의 `AI-in-Devils-Plan`을 흥미롭게 보다가, 평소 다양한 두뇌 서바이벌 프로그램(《더 지니어스》, 《소사이어티 게임》, 《피의 게임》, 《데블스 플랜》 등)을 즐겨 본 팬으로서 한 가지 아이디어가 떠올랐습니다.

_"고정된 가상의 AI 에이전트 16명 대신, 내가 좋아하는 서바이벌 플레이어들의 성향·화법·전술을 AI 에이전트에 이식해서 **내가 원하는 조합으로 직접 매치를 돌려보면** 얼마나 재밌을까?"_

그 상상을 실현하기 위해 원작의 훌륭한 게임 엔진 위에 **커스텀 후보군 시스템, 게임별 인원 맞춤 선택 UI, 경기 요약 기능, Windows 호환성**을 더해 본 프로젝트를 만들게 되었습니다.

---

## 원본 대비 주요 추가 · 개선 기능

- **게임별 인원 맞춤 플레이어 선택 UI (`/roster`)**: 16명 고정 선택이 아니라, 플레이할 게임(2명~16명)을 먼저 고르면 정원에 맞춰 플레이어를 선택·저장하고 전용 PowerShell 실행 명령어를 자동 생성합니다.
- **커스텀 페르소나 엔진 (`games/personas.py`)**: `games/roster.json`에 정의한 능력치(`brain`, `politics`, `risk`, `loyalty`), 말투(`speech_style`), 대표 전술, 6개 성향 항목을 AI 에이전트에 주입합니다.
- **매치별 이름 영구 고정 & 인라인 제목 수정**: 각 경기 폴더에 `roster_names.json`과 `match_meta.json`을 저장해, 나중에 라인업을 바꿔도 과거 리플레이의 참가자 이름과 커스텀 제목이 그대로 유지됩니다.
- **✨ 경기 요약 모달 (`scripts/summarize_match.py`)**: 리플레이 상단 버튼 한 번으로 경기 소요시간, 활동량 표, 그리고 무료 Gemini Flash-Lite 기반 하이라이트 요약을 팝업으로 확인할 수 있습니다.
- **UI · 성능 · Windows 환경 개선**: 홈 화면 게임 종류 필터(메인/감옥/유배지/결승), `mtime` 캐싱으로 빠른 리플레이 목록 로딩, Windows(`fcntl` 미지원·`npm.cmd`·UTF-8 인코딩) 호환을 적용했습니다.

---

## 빠른 시작 (Quick Start)

상세한 설치 방법, 커스텀 `roster.json` 작성법, Codex · Claude Code · API 실행 옵션, 문제 해결은 [상세 사용 가이드 (HOW\_TO\_USE.md)](https://www.google.com/search?q=HOW_TO_USE.md)를 참고해 주세요.

```powershell
# 1. 저장소 클론 및 의존성 설치 (Python 3.12 + Node.js 필요)
git clone https://github.com/hj7321/AI-in-Devils-Plan-AllStars.git
cd AI-in-Devils-Plan-AllStars
uv sync --locked --python 3.12
npm --prefix web/ui ci --ignore-scripts

# 2. 샘플 로스터 복사 (이후 games/roster.json을 원하는 인물/성향으로 자유롭게 편집)
Copy-Item games/roster.example.json games/roster.json

# 3. 로컬 웹 서버 실행 (리플레이 뷰어 + 플레이어 선택 UI)
python -m web.spectator
```

1. 브라우저에서 `http://127.0.0.1:8765/roster`를 열어 **플레이할 게임과 참가자**를 선택하고 저장합니다.
2. 화면 우측 하단에 자동 생성된 **PowerShell 실행 명령어**를 복사해 새 터미널에서 실행합니다.
3. `http://127.0.0.1:8765/`에서 실시간으로 경기를 관전하고, 종료 후 상단 **`✨ 경기 요약`** 버튼으로 하이라이트를 확인합니다.

---

## 프로젝트 문서

- **[상세 사용 가이드 (HOW\_TO\_USE.md)](https://www.google.com/search?q=HOW_TO_USE.md)**: 설치, 커스텀 로스터 제작, Codex/API 실행, `--resume` 재개, 트러블슈팅
- **[로스터 스키마 (games/roster\_schema.md)](https://www.google.com/search?q=games%2Froster_schema.md)**: `games/roster.json` 데이터 구조 및 스탯 기준

---

## 라이선스 및 권리 안내

- 소스 코드는 원작과 동일하게 **MIT 라이선스**([LICENSE](https://www.google.com/search?q=LICENSE))를 따릅니다.
- 방송 프로그램의 명칭·상표, 방송을 참고한 세트장·피스 디자인 등 원작에서 MIT 적용 제외로 명시된 자산 및 각 방송·출연진 관련 지식재산권·인격권은 해당 권리자에게 있습니다.
- 본 프로젝트는 광고·후원·유료 결제 없이 비상업적 학습 및 개인 시뮬레이션 목적으로 제작되었습니다.
