#!/usr/bin/env python3
"""
한국 서바이벌 출연자의 원천 자료를 자동 생성(Gemini 무료 티어 기본 지원)하고
LLM API로 페르소나를 추출해 games/roster.json에 스키마 검증 후 자동 병합하는 스크립트.

사용 예시:
  # 1) 무료 모드로 1명 자동 수집 + roster.json 추출 (장동민 테스트)
  python scripts/build_roster.py --auto-research --seed-file raw_data/players_seed.json --player jang_dongmin --overwrite

  # 2) 명단 파일(raw_data/players_seed.json)로 전체 일괄 자동 생성 (무료 티어)
  python scripts/build_roster.py --auto-research --seed-file raw_data/players_seed.json --delay 5

  # 3) 유료 티어에서 구글 검색까지 켜고 싶을 때 (--use-search 추가)
  python scripts/build_roster.py --auto-research --use-search --model gemini-3.8-flash --seed-file raw_data/players_seed.json

  # 4) 이미 채워둔 raw_data/<id>.md 파일들만 roster.json으로 추출
  python scripts/build_roster.py --provider gemini --model gemini-3.5-flash-lite
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RAW_DIR = PROJECT_ROOT / "raw_data"
DEFAULT_ROSTER_PATH = PROJECT_ROOT / "games" / "roster.json"

REQUIRED_PERSONA_KEYS = (
    "판단",
    "선택과 위험",
    "협상과 정보",
    "경기에서의 적용",
    "전략 메모",
    "약점과 편향",
)
REQUIRED_STAT_KEYS = ("brain", "politics", "risk", "loyalty")

RESEARCH_PROMPT_TEMPLATE = """한국 두뇌·심리 서바이벌 출연자 '{display_name}'(주요 출연작: {shows})의 플레이 성향을 아래 4개 섹션으로 구체적으로 정리하세요.

### [1. 행적 및 총평]
- 전체 플레이 스타일, 강점, 약점 요약

### [2. 본인 인터뷰 및 리뷰 발언]
- 종영 인터뷰, 리뷰 방송 등에서 본인이 직접 밝힌 전략 기준이나 가치관

### [3. 대표 의사결정 장면 3~5개 (상황 -> 선택 -> 이유)]
- 연합 결성, 배신, 승부수, 데스매치, 실수 등 성향이 가장 잘 드러난 실제 장면 3~5개

### [4. 시청자 보조 평가]
- 커뮤니티·시청자들이 꼽는 특유의 습관, 멘탈 패턴, 한계점

인사말이나 서론 없이 바로 '### [1. 행적 및 총평]'부터 시작하세요. 확실히 아는 사실 위주로 한국어로 간결하고 밀도 있게 작성하고, 불확실한 내용은 지어내지 마세요."""

SYSTEM_PROMPT = """당신은 한국 두뇌 서바이벌 AI 시뮬레이션의 페르소나 설계자입니다.
제공된 출연자의 원천 자료(행적·총평, 인터뷰/리뷰, 대표 의사결정 장면, 시청자 보조 평가)를 분석해,
이 인물의 의사결정 스타일을 일반화된 AI 행동 지침 JSON으로 추출하세요.

[작성 규칙]
1. 실명, 특정 방송 프로그램명, 과거 게임 고유명사, 인터넷 밈은 절대 쓰지 말고
   어떤 전략 서바이벌 게임에도 적용할 수 있는 '일반화된 행동 원칙'으로 작성하세요.
2. 추상적 형용사 대신 "~한 상황에서는 ~를 먼저 확인하고 ~처럼 행동해라" 형태의 구체적 명령문으로 쓰세요.
3. persona의 각 6개 항목은 2~4문장(한국어)으로 밀도 있게 작성하세요.
4. '약점과 편향'에는 자료에서 실제로 드러난 인간적 한계나 반복 실수 패턴 1~2가지를 반드시 넣으세요.
5. stats(1~5 정수)는 서바이벌 올스타 풀 안에서의 상대 기준을 따르세요:
   - brain (암기·추리·규칙 해석·수리·실전 전략 종합 두뇌 역량):
     5=최상급 두뇌/전략 도출(장동민·오현민·현경렬급), 4=복잡한 규칙 빠른 이해 및 전략 주도(홍진호·하석진급),
     3=기본 이해 무난·감/협업 해결(이상민급), 2=정치·심리·팀플레이 의존, 1=규칙/계산 잦은 실수
   - politics (연합 설계·외교·여론 주도):
     5=다수 연합 조직·판 전체 지배(장동민·이상민급), 4=핵심 연합 중심축·막후 조율(홍진호·서출구급),
     3=소수 거래·연합 능숙(오현민·김경훈급), 2=수동적 합류·개인전 비중 높음, 1=초반 고립/정치 약함
   - risk (도박·블러핑·승부수 성향, 높을수록 공격적):
     5=판 엎는 하이리스크 도박/변칙(김경훈·김동재급), 4=승부처 과감 베팅(장동민·홍진호·이상민급),
     3=안정·공격 균형, 2=기대값·안전권 최우선(오현민·존박급), 1=극단적 안전제일
   - loyalty (약속·의리·기존 연합 유지, 높을수록 의리파):
     5=손해 봐도 의리 끝까지 유지, 4=아군 챙기고 명분 없는 배신 회피(장동민·홍진호·오현민급),
     3=평소 신뢰 지키되 생존·우승 시 유연 변경(이상민급), 2=이익 따라 언제든 배신/이중플레이(김경훈급),
     1=극단적 실리·배신형
6. 마크다운 코드블록 없이 순수 JSON 객체만 출력하세요.

[출력 JSON 스키마]
{
  "archetype": "한 줄 아키타입 요약",
  "tags": ["태그1", "태그2", "태그3", "태그4"],
  "stats": {
    "brain": 1,
    "politics": 1,
    "risk": 1,
    "loyalty": 1
  },
  "speech_style": "대화·협상·귓속말에서의 말투, 어조, 설득 화법",
  "preferred_ally_type": "선호하는 파트너 유형과 경계하는 상대 유형",
  "signature_tactics": [
    "대표 전술 1",
    "대표 전술 2",
    "대표 전술 3"
  ],
  "persona": {
    "판단": "...",
    "선택과 위험": "...",
    "협상과 정보": "...",
    "경기에서의 적용": "...",
    "전략 메모": "...",
    "약점과 편향": "..."
  }
}
"""

RAW_TEMPLATE = """---
display_name: {display_name}
codename: {codename}
shows: {shows}
win_count: {win_count}
sources: {sources}
---

# {display_name}

{body}
"""


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def get_gemini_api_key() -> str:
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY(또는 GOOGLE_API_KEY)가 설정되어 있지 않습니다. .env 파일을 확인하세요."
        )
    return api_key


def format_http_error(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        try:
            detail = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            detail = ""
        return f"HTTP {exc.code} {exc.reason}" + (f" | {detail}" if detail else "")
    return str(exc)


def parse_raw_file(path: Path) -> tuple[dict[str, Any], str]:
    """YAML frontmatter(--- ... ---) 또는 구형 구분선(===)에서 메타데이터와 본문을 분리합니다."""
    text = path.read_text(encoding="utf-8")
    stripped = text.lstrip()

    if stripped.startswith("---"):
        parts = stripped.split("---", 2)
        if len(parts) == 3:
            header_text, body = parts[1], parts[2]
        else:
            header_text, body = "", text
    elif "===" in text:
        header_text, body = text.split("===", 1)
    else:
        header_text, body = "", text

    meta: dict[str, Any] = {
        "display_name": path.stem,
        "codename": "",
        "shows": [],
        "win_count": 0,
        "sources": [],
    }
    for line in header_text.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip().lower()
        val = val.strip()
        if key in ("display_name", "codename"):
            meta[key] = val
        elif key in ("shows", "sources"):
            meta[key] = [x.strip() for x in val.split(",") if x.strip()]
        elif key == "win_count":
            try:
                meta["win_count"] = int(val)
            except ValueError:
                meta["win_count"] = 0

    return meta, body.strip()


def call_gemini_research(
    model: str, display_name: str, shows: list[str], use_search: bool = False
) -> tuple[str, list[str]]:
    """Gemini API로 4가지 원천 자료를 자동 생성합니다. (use_search=True면 구글 검색 사용)"""
    api_key = get_gemini_api_key()
    prompt = RESEARCH_PROMPT_TEMPLATE.format(
        display_name=display_name,
        shows=", ".join(shows) if shows else "한국 두뇌 서바이벌",
    )
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    if use_search:
        payload["tools"] = [{"google_search": {}}]

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    candidate = data["candidates"][0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()

    urls: list[str] = []
    chunks = candidate.get("groundingMetadata", {}).get("groundingChunks", [])
    for ch in chunks:
        uri = ch.get("web", {}).get("uri")
        if uri and uri not in urls:
            urls.append(uri)

    return text, urls[:5]


def call_gemini_extract(model: str, user_content: str) -> str:
    """Gemini API로 원천 자료에서 구조화된 페르소나 JSON을 추출합니다."""
    api_key = get_gemini_api_key()
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_content}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    parts = data["candidates"][0].get("content", {}).get("parts", [])
    return "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()


def call_openai(model: str, user_content: str) -> str:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY 환경 변수가 설정되어 있지 않습니다.")

    payload = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.3,
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def call_anthropic(model: str, user_content: str) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY 환경 변수가 설정되어 있지 않습니다.")

    payload = {
        "model": model,
        "max_tokens": 2500,
        "temperature": 0.3,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_content}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["content"][0]["text"]


def strip_code_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def validate_extracted(obj: dict[str, Any]) -> None:
    for field in ("archetype", "speech_style", "preferred_ally_type"):
        if not isinstance(obj.get(field), str) or not obj[field].strip():
            raise ValueError(f"필수 문자열 필드 누락 또는 빈 값: {field}")

    for list_field in ("tags", "signature_tactics"):
        val = obj.get(list_field)
        if not isinstance(val, list) or len(val) == 0:
            raise ValueError(f"필수 리스트 필드 누락 또는 빈 값: {list_field}")

    stats = obj.get("stats")
    if not isinstance(stats, dict):
        raise ValueError("stats 객체 누락")
    for k in REQUIRED_STAT_KEYS:
        v = stats.get(k)
        if not isinstance(v, int) or not (1 <= v <= 5):
            raise ValueError(f"stats.{k}는 1~5 정수여야 합니다 (현재값: {v})")

    persona = obj.get("persona")
    if not isinstance(persona, dict):
        raise ValueError("persona 객체 누락")
    for k in REQUIRED_PERSONA_KEYS:
        if not isinstance(persona.get(k), str) or not persona[k].strip():
            raise ValueError(f"persona.{k} 누락 또는 빈 값")


def load_roster(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"default_lineup": [], "players": {}}


def save_roster(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def run_auto_research(args: argparse.Namespace) -> list[Path]:
    """Gemini API로 raw_data/<id>.md 원천 파일을 자동 생성합니다."""
    targets: list[dict[str, Any]] = []
    if args.seed_file:
        seed_data = json.loads(args.seed_file.read_text(encoding="utf-8"))
        targets = seed_data if isinstance(seed_data, list) else seed_data.get("players", [])
        if args.player:
            targets = [t for t in targets if t.get("id") == args.player]
    elif args.player:
        targets = [
            {
                "id": args.player,
                "display_name": args.name or args.player,
                "codename": args.codename or "",
                "shows": [s.strip() for s in (args.shows or "").split(",") if s.strip()],
                "win_count": args.wins,
            }
        ]
    else:
        raise RuntimeError("--auto-research 사용 시 --player 또는 --seed-file을 지정하세요.")

    args.raw_dir.mkdir(parents=True, exist_ok=True)
    generated_files: list[Path] = []
    mode_label = "구글 검색 포함" if args.use_search else "무료 기본 모드"

    for i, item in enumerate(targets):
        pid = item["id"]
        target_file = args.raw_dir / f"{pid}.md"
        if target_file.exists() and not args.overwrite:
            print(f"[수집 건너뜀] 이미 원천 파일 존재: {target_file}")
            generated_files.append(target_file)
            continue

        display_name = item.get("display_name", pid)
        shows = item.get("shows", [])
        print(f"[원천 정리 중 ({mode_label})] {pid} ({display_name}) -> {args.model} ...")
        try:
            research_text, urls = call_gemini_research(
                args.model, display_name, shows, use_search=args.use_search
            )
        except (urllib.error.URLError, RuntimeError, KeyError) as exc:
            print(f"[수집 실패] {pid}: {format_http_error(exc)}")
            continue

        content = RAW_TEMPLATE.format(
            display_name=display_name,
            codename=item.get("codename", ""),
            shows=", ".join(shows),
            win_count=item.get("win_count", 0),
            sources=", ".join(urls),
            body=research_text,
        )
        target_file.write_text(content, encoding="utf-8")
        generated_files.append(target_file)
        print(f"[수집 완료] {target_file}")

        if args.delay > 0 and i < len(targets) - 1:
            time.sleep(args.delay)

    return generated_files


def main() -> int:
    parser = argparse.ArgumentParser(description="원천 자료 생성 및 games/roster.json 페르소나 일괄 추출")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR, help="원천 마크다운 폴더 경로")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER_PATH, help="출력 roster.json 경로")
    parser.add_argument("--player", type=str, help="특정 플레이어 ID 1명만 실행 (예: jang_dongmin)")
    parser.add_argument("--name", type=str, help="--auto-research 1명 실행 시 한글 이름 (예: 장동민)")
    parser.add_argument("--codename", type=str, help="--auto-research 1명 실행 시 익명 코드명")
    parser.add_argument("--shows", type=str, help="--auto-research 1명 실행 시 쉼표로 구분된 출연작")
    parser.add_argument("--wins", type=int, default=0, help="--auto-research 1명 실행 시 우승 횟수")
    parser.add_argument("--seed-file", type=Path, help="--auto-research 일괄 실행용 명단 JSON 경로")
    parser.add_argument("--auto-research", action="store_true", help="Gemini API로 원천 자료 자동 생성")
    parser.add_argument("--use-search", action="store_true", help="구글 검색 그라운딩 사용 (유료 티어 권장)")
    parser.add_argument("--init-template", type=str, help="raw_data/<id>.md 빈 템플릿 파일 생성")
    parser.add_argument("--provider", choices=("gemini", "openai", "anthropic"), default="gemini")
    parser.add_argument("--model", type=str, default="gemini-3.5-flash-lite")
    parser.add_argument("--effort", choices=("low", "medium", "high", "xhigh"), default="medium")
    parser.add_argument("--delay", type=float, default=5.0, help="무료 티어 속도 제한 방지용 호출 간 대기(초)")
    parser.add_argument("--overwrite", action="store_true", help="이미 존재하는 파일·항목도 덮어쓰기")
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")

    if args.init_template:
        args.raw_dir.mkdir(parents=True, exist_ok=True)
        target = args.raw_dir / f"{args.init_template}.md"
        if target.exists():
            print(f"[건너뜀] 이미 파일이 존재합니다: {target}")
            return 0
        default_body = (
            "### [1. 행적 및 총평]\n(붙여넣기)\n\n"
            "### [2. 본인 인터뷰 및 리뷰 발언]\n(붙여넣기)\n\n"
            "### [3. 대표 의사결정 장면 3~5개 (상황 -> 선택 -> 이유)]\n- \n\n"
            "### [4. 시청자 보조 평가]\n(붙여넣기)"
        )
        target.write_text(
            RAW_TEMPLATE.format(
                display_name=args.init_template,
                codename="",
                shows="",
                win_count=0,
                sources="",
                body=default_body,
            ),
            encoding="utf-8",
        )
        print(f"[생성 완료] 원천 자료 템플릿: {target}")
        return 0

    if args.auto_research:
        files = run_auto_research(args)
    else:
        if not args.raw_dir.exists():
            print(f"[오류] 원천 폴더가 없습니다: {args.raw_dir}")
            return 1
        if args.player:
            files = [args.raw_dir / f"{args.player}.md"]
            if not files[0].exists():
                print(f"[오류] 파일을 찾을 수 없습니다: {files[0]}")
                return 1
        else:
            files = sorted(args.raw_dir.glob("*.md"))

    if not files:
        print("[안내] 처리할 원천 파일이 없습니다.")
        return 0

    roster = load_roster(args.roster)
    updated = 0

    for i, file_path in enumerate(files):
        pid = file_path.stem
        if pid in roster["players"] and not args.overwrite:
            print(f"[추출 건너뜀] 이미 roster.json에 존재함 (--overwrite로 갱신): {pid}")
            continue

        meta, body = parse_raw_file(file_path)
        if not body:
            print(f"[경고] 본문이 비어 있어 건너뜁니다: {file_path}")
            continue

        print(f"[페르소나 추출 중] {pid} ({meta['display_name']}) -> {args.provider}:{args.model} ...")
        try:
            if args.provider == "gemini":
                raw_response = call_gemini_extract(args.model, body)
            elif args.provider == "openai":
                raw_response = call_openai(args.model, body)
            else:
                raw_response = call_anthropic(args.model, body)

            extracted = json.loads(strip_code_fences(raw_response))
            validate_extracted(extracted)
        except (urllib.error.URLError, ValueError, json.JSONDecodeError, RuntimeError, KeyError) as exc:
            print(f"[추출 실패] {pid}: {format_http_error(exc)}")
            continue

        roster["players"][pid] = {
            "display_name": meta["display_name"],
            "codename": meta["codename"] or f"플레이어 {pid[:4].upper()}",
            "shows": meta["shows"],
            "win_count": meta["win_count"],
            "archetype": extracted["archetype"],
            "tags": extracted["tags"],
            "stats": extracted["stats"],
            "speech_style": extracted["speech_style"],
            "preferred_ally_type": extracted["preferred_ally_type"],
            "signature_tactics": extracted["signature_tactics"],
            "default_model": {
                "provider": args.provider,
                "model": args.model,
                "effort": args.effort,
            },
            "persona": extracted["persona"],
            "sources": meta["sources"],
        }

        if pid not in roster["default_lineup"] and len(roster["default_lineup"]) < 16:
            roster["default_lineup"].append(pid)

        save_roster(args.roster, roster)
        updated += 1
        print(f"[저장 완료] {pid} -> {args.roster}")

        if args.delay > 0 and i < len(files) - 1:
            time.sleep(args.delay)

    print(f"\n완료: 총 {updated}명 업데이트됨 (현재 전체 풀: {len(roster['players'])}명)")
    return 0


if __name__ == "__main__":
    sys.exit(main())