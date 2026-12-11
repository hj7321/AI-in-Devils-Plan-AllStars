"""
games/roster.json에서 선택된 16명의 페르소나를 읽어 기존 엔진의 P01~P16 슬롯에 매핑하는 모듈.

- 기본 라인업: games/roster.json의 `default_lineup` (16명)
- 실행 시 임시 교체: 환경변수 `DEVILS_PLAN_ROSTER="id1,id2,...,id16"`
- 현재 매핑 확인: `python -m games.personas`
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

ROSTER_PATH = Path(__file__).resolve().parent / "roster.json"
DEFAULT_SLOTS = [f"P{i:02d}" for i in range(1, 17)]

RULE_PRIORITY_NOTICE = (
    "경기 규칙과 현재 단계의 허용 행동이 최우선이다. "
    "아래 페르소나는 규칙이 허용하는 범위 안에서 판단과 협상의 방향을 정할 때 참고한다.\n"
    "대화·협상 발언 원칙: 딱딱한 보고서체('~합시다', '~선택하겠습니다' 같은 기계적 반복)를 피하고, "
    "실제 두뇌 서바이벌 예능 참가자처럼 아래 '말투와 화법'을 살린 자연스러운 한국어 구어체로 짧고 생동감 있게 말하라. "
    "앞사람이 한 말을 그대로 되풀이하지 말고, 새로운 근거·질문·견제·제안이 없으면 과감히 pass하라."
)


def _load_roster_data() -> dict[str, Any]:
    if not ROSTER_PATH.exists():
        raise FileNotFoundError(
            f"로스터 파일을 찾을 수 없습니다: {ROSTER_PATH}\n"
            "먼저 scripts/build_roster.py로 games/roster.json을 생성하세요."
        )
    return json.loads(ROSTER_PATH.read_text(encoding="utf-8"))


def _resolve_lineup_ids(data: dict[str, Any]) -> list[str]:
    players: dict[str, Any] = data.get("players", {})
    if not players:
        raise ValueError("games/roster.json의 players가 비어 있습니다.")

    env_raw = os.environ.get("DEVILS_PLAN_ROSTER", "").strip()
    if env_raw:
        chosen = [pid.strip() for pid in env_raw.split(",") if pid.strip()]
    else:
        chosen = list(data.get("default_lineup", []))

    valid: list[str] = []
    for pid in chosen:
        if pid in players and pid not in valid:
            valid.append(pid)

    # 16명 미만이면 나머지 후보풀에서 순서대로 채워 슬롯 누락 방지
    if len(valid) < 16:
        for pid in players:
            if pid not in valid:
                valid.append(pid)
            if len(valid) >= 16:
                break

    return valid[:16]


def build_persona_prompt(entry: dict[str, Any]) -> str:
    """실명·방송명을 제외하고 AI 에이전트에 주입할 일반화된 페르소나 텍스트를 조립합니다."""
    lines: list[str] = []

    archetype = entry.get("archetype", "").strip()
    if archetype:
        lines.append(f"- 아키타입: {archetype}")

    speech = entry.get("speech_style", "").strip()
    if speech:
        lines.append(f"- 말투와 화법: {speech}")

    ally = entry.get("preferred_ally_type", "").strip()
    if ally:
        lines.append(f"- 선호/경계 파트너: {ally}")

    tactics = entry.get("signature_tactics", [])
    if tactics:
        lines.append(f"- 대표 전술: {', '.join(tactics)}")

    persona_map = entry.get("persona", {})
    for key, value in persona_map.items():
        if isinstance(value, str) and value.strip():
            lines.append(f"- {key}: {value.strip()}")

    return "\n".join(lines)


def get_active_roster_map() -> dict[str, dict[str, Any]]:
    """현재 활성화된 P01~P16 슬롯과 플레이어 메타데이터 매핑을 반환합니다."""
    data = _load_roster_data()
    players = data["players"]
    lineup_ids = _resolve_lineup_ids(data)
    return {
        f"P{idx:02d}": {"id": pid, **players[pid]}
        for idx, pid in enumerate(lineup_ids, start=1)
    }


def load_active_personas() -> dict[str, str]:
    """기존 레포의 PERSONAS 딕셔너리 형식(P01~P16 -> 문자열)으로 반환합니다."""
    roster_map = get_active_roster_map()
    return {slot: build_persona_prompt(entry) for slot, entry in roster_map.items()}


# 기존 레포 호환용 전역 딕셔너리
PERSONAS: dict[str, str] = load_active_personas()

def _snapshot_match_roster_names() -> None:
    """매치 실행 시 --output 폴더에 당시 P01~P16 이름 매핑(roster_names.json)을 영구 저장합니다."""
    out_arg = None
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--output" and i + 1 < len(argv):
            out_arg = argv[i + 1]
            break
        if arg.startswith("--output="):
            out_arg = arg.split("=", 1)[1]
            break
    if not out_arg:
        return
    try:
        out_dir = Path(out_arg).parent
        snap_path = out_dir / "roster_names.json"
        if snap_path.exists():
            return
        roster_map = get_active_roster_map()
        name_map = {slot: (entry.get("display_name") or entry["id"]) for slot, entry in roster_map.items()}
        out_dir.mkdir(parents=True, exist_ok=True)
        snap_path.write_text(json.dumps(name_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        meta_path = out_dir / "match_meta.json"
        if not meta_path.exists():
            raw_roster = _load_roster_data()
            custom_title = str(raw_roster.get("next_match_title") or "").strip()
            if custom_title:
                meta_path.write_text(json.dumps({"title": custom_title}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


_snapshot_match_roster_names()

def persona_context(player_id: str) -> str:
    """게임 엔진에서 호출하는 표준 페르소나 컨텍스트 반환 함수."""
    body = PERSONAS.get(player_id)
    if not body:
        # 환경변수가 런타임에 변경됐을 가능성 대비 재로드
        refreshed = load_active_personas()
        body = refreshed.get(player_id, "")
    if not body:
        return ""
    return f"내 경기 페르소나 · {player_id}\n{RULE_PRIORITY_NOTICE}\n\n{body}"


def active_lineup_summary() -> str:
    """현재 P01~P16에 누가 배치됐는지 터미널 출력용 요약 표를 반환합니다."""
    roster_map = get_active_roster_map()
    rows = ["슬롯 | ID | 이름 | 아키타입 | stats(B/P/R/L)"]
    rows.append("-" * 78)
    for slot, entry in roster_map.items():
        s = entry.get("stats", {})
        stat_str = f"{s.get('brain', '-')}/{s.get('politics', '-')}/{s.get('risk', '-')}/{s.get('loyalty', '-')}"
        rows.append(
            f"{slot} | {entry['id']:<16} | {entry.get('display_name', ''):<6} | "
            f"{entry.get('archetype', '')[:26]} | {stat_str}"
        )
    return "\n".join(rows)


if __name__ == "__main__":
    print(active_lineup_summary())