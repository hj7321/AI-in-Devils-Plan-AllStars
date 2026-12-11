#!/usr/bin/env python3
"""
games/roster.json의 64명 페르소나를 2단계로 자동 검수하고
raw_data/audit_report.md 리포트를 생성하는 스크립트.

사용 예시:
  # 1단계 정적 규칙 검사만 빠르게 실행 (API 호출 0회, 1초 컷)
  python scripts/audit_roster.py

  # 1단계 정적 검사 + 2단계 AI 심판관 사실·점수 교차 검증 (10명씩 묶어 호출, 무료 티어 가능)
  python scripts/audit_roster.py --ai-check --delay 5
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROSTER_PATH = PROJECT_ROOT / "games" / "roster.json"
DEFAULT_REPORT_PATH = PROJECT_ROOT / "raw_data" / "audit_report.md"

FORBIDDEN_SHOW_TERMS = (
    "더 지니어스",
    "지니어스",
    "소사이어티 게임",
    "소사이어티",
    "데블스 플랜",
    "데블스플랜",
    "피의 게임",
    "피겜",
    "타임 호텔",
    "더 커뮤니티",
    "베팅 온 팩트",
    "라이프스 게임",
    "Life's Game",
)

ANCHOR_EXPECTATIONS = {
    "jang_dongmin": {"brain": 5, "politics": 5},
    "oh_hyunmin": {"brain": 5},
    "hyun_kyunglyul": {"brain": 5},
    "lee_sangmin": {"politics": 5},
    "kim_kyunghoon": {"risk": 5},
}

STAT_KEYS = ("brain", "politics", "risk", "loyalty")

AI_AUDIT_PROMPT = """당신은 한국 두뇌 서바이벌 AI 페르소나 검수관입니다.
아래 제공된 플레이어들의 `roster.json` 항목을 검토하고, **문제가 있는 플레이어만** 골라 간결하게 지적하세요.

[검토 기준]
1. **사실 오류**: 실제 서바이벌 행적과 명백히 반대되는 강점·약점 서술 (예: 암기력이 최강급인 장동민에게 '암기 약세'라고 적는 식).
2. **stats 점수 불균형**: 아래 앵커 기준 대비 지나치게 과대·과소 평가된 항목.
   - brain(종합 두뇌): 5=장동민·오현민·현경렬·허성범급, 4=홍진호·하석진급, 3=이상민급
   - politics(정치·외교): 5=장동민·이상민·엠제이킴급, 4=홍진호·서출구급, 3=오현민·김경훈급
   - risk(도박·승부수): 5=김경훈·김동재급, 4=장동민·홍진호·이상민급, 2=오현민·존박급
   - loyalty(의리·약속): 4=장동민·홍진호·오현민급, 3=이상민급, 2=김경훈급
3. **개성 부족**: 해당 인물의 시그니처 성향이 빠지고 누구에게나 맞는 뻔한 모범생 문장으로 뽑힌 경우.

[출력 형식]
- 문제가 없는 플레이어는 생략하고, 수정이 필요한 플레이어만 아래 마크다운 불릿으로 정리하세요.
- 형식:
  - **`player_id` (이름)**: [문제 유형] 구체적 지적 사항 -> **수정 제안**
- 이번 묶음에 심각한 문제가 없으면 "특이 사항 없음" 한 줄만 출력하세요.
"""


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_gemini_api_key() -> str:
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY(또는 GOOGLE_API_KEY)가 .env에 설정되어 있지 않습니다.")
    return api_key


def call_gemini_audit(model: str, batch_payload: str, retries: int = 2) -> str:
    api_key = get_gemini_api_key()
    payload = {
        "systemInstruction": {"parts": [{"text": AI_AUDIT_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": batch_payload}]}],
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0].get("content", {}).get("parts", [])
            return "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < retries:
                wait = 6 * (attempt + 1)
                print(f"  [일시 오류 HTTP {exc.code}] {wait}초 후 재시도...")
                time.sleep(wait)
                continue
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

    raise RuntimeError("최대 재시도 횟수 초과")


def run_static_audit(players: dict[str, dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    lines.append(f"## 1. 정적 규칙 검수 결과 (총 {len(players)}명)\n")

    # 1) 금지어(실명·방송명) 누출 검사
    leak_issues: list[str] = []
    short_issues: list[str] = []
    anchor_issues: list[str] = []

    stat_counters = {k: Counter() for k in STAT_KEYS}
    stat_sums = {k: 0 for k in STAT_KEYS}

    for pid, entry in players.items():
        name = entry.get("display_name", pid)
        persona = entry.get("persona", {})
        stats = entry.get("stats", {})

        # stats 집계
        for k in STAT_KEYS:
            v = stats.get(k)
            if isinstance(v, int):
                stat_counters[k][v] += 1
                stat_sums[k] += v

        # 앵커 체크
        if pid in ANCHOR_EXPECTATIONS:
            for k, expected in ANCHOR_EXPECTATIONS[pid].items():
                actual = stats.get(k)
                if actual != expected:
                    anchor_issues.append(
                        f"- **`{pid}` ({name})**: `stats.{k}` 현재 **{actual}** (권장 앵커 기준: **{expected}**)"
                    )

        # 텍스트 검사 대상
        check_fields = {
            "archetype": entry.get("archetype", ""),
            "speech_style": entry.get("speech_style", ""),
            "preferred_ally_type": entry.get("preferred_ally_type", ""),
            "signature_tactics": " ".join(entry.get("signature_tactics", [])),
        }
        for pk, pv in persona.items():
            check_fields[f"persona.{pk}"] = pv
            if len(pv.strip()) < 25:
                short_issues.append(f"- **`{pid}` ({name})**: `persona.{pk}` 내용이 너무 짧음 ({len(pv.strip())}자)")

        forbidden = list(FORBIDDEN_SHOW_TERMS)
        if len(name) >= 2:
            forbidden.append(name)

        found_terms = []
        for field_name, text in check_fields.items():
            for term in forbidden:
                if term in text:
                    found_terms.append(f"`{term}` ({field_name})")
        if found_terms:
            leak_issues.append(f"- **`{pid}` ({name})**: 금지어 포함 -> " + ", ".join(found_terms))

    # stats 분포표
    lines.append("### `stats` 전체 점수 분포\n")
    lines.append("| 지표 | 1점 | 2점 | 3점 | 4점 | 5점 | 평균 |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    n = max(len(players), 1)
    for k in STAT_KEYS:
        c = stat_counters[k]
        avg = stat_sums[k] / n
        lines.append(f"| `{k}` | {c[1]} | {c[2]} | {c[3]} | {c[4]} | {c[5]} | **{avg:.2f}** |")
    lines.append("")

    # 금지어 누출
    lines.append(f"### 실명·프로그램명 누출 경고 ({len(leak_issues)}건)\n")
    lines.extend(leak_issues if leak_issues else ["- 검출된 누출 없음"])
    lines.append("")

    # 앵커 기준 불일치
    lines.append(f"### 앵커 플레이어 점수 불일치 ({len(anchor_issues)}건)\n")
    lines.extend(anchor_issues if anchor_issues else ["- 모든 앵커 기준 일치"])
    lines.append("")

    # 길이 부족
    lines.append(f"### 서술 길이 부족 경고 ({len(short_issues)}건)\n")
    lines.extend(short_issues if short_issues else ["- 길이 부족 항목 없음"])
    lines.append("")

    return lines


def run_ai_audit(
    players: dict[str, dict[str, Any]], model: str, batch_size: int, delay: float
) -> list[str]:
    lines: list[str] = ["## 2. AI 심판관 교차 검증 리포트\n"]
    items = list(players.items())
    total_batches = (len(items) + batch_size - 1) // batch_size

    for b_idx in range(total_batches):
        chunk = items[b_idx * batch_size : (b_idx + 1) * batch_size]
        summary_list = []
        for pid, entry in chunk:
            summary_list.append(
                {
                    "id": pid,
                    "display_name": entry.get("display_name"),
                    "shows": entry.get("shows"),
                    "win_count": entry.get("win_count"),
                    "archetype": entry.get("archetype"),
                    "stats": entry.get("stats"),
                    "weakness": entry.get("persona", {}).get("약점과 편향"),
                    "judgment": entry.get("persona", {}).get("판단"),
                    "negotiation": entry.get("persona", {}).get("협상과 정보"),
                }
            )

        names = ", ".join(x["display_name"] for x in summary_list)
        print(f"[AI 검수 {b_idx + 1}/{total_batches}] {names} ...")
        try:
            result = call_gemini_audit(model, json.dumps(summary_list, ensure_ascii=False, indent=2))
        except RuntimeError as exc:
            result = f"- [검수 실패] {exc}"

        lines.append(f"### 배치 {b_idx + 1} ({names})\n")
        lines.append(result)
        lines.append("")

        if delay > 0 and b_idx < total_batches - 1:
            time.sleep(delay)

    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="games/roster.json 자동 검수 스크립트")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--ai-check", action="store_true", help="Gemini API로 사실 오류·점수 균형 교차 검증 실행")
    parser.add_argument("--model", type=str, default="gemini-3.5-flash-lite")
    parser.add_argument("--batch-size", type=int, default=10, help="AI 검수 1회당 묶음 인원수")
    parser.add_argument("--delay", type=float, default=5.0, help="배치 호출 간 대기 시간(초)")
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")

    if not args.roster.exists():
        print(f"[오류] roster.json을 찾을 수 없습니다: {args.roster}")
        return 1

    data = json.loads(args.roster.read_text(encoding="utf-8"))
    players = data.get("players", {})
    if not players:
        print("[안내] roster.json에 등록된 플레이어가 없습니다.")
        return 0

    report_lines = ["# `games/roster.json` 자동 검수 리포트\n"]
    report_lines.extend(run_static_audit(players))

    if args.ai_check:
        report_lines.extend(run_ai_audit(players, args.model, args.batch_size, args.delay))

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(report_lines).strip() + "\n", encoding="utf-8")
    print(f"\n[검수 완료] 리포트 저장됨: {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())