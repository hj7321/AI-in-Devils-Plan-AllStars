#!/usr/bin/env python3
"""
games/roster.json의 전체 후보풀(64명)에서 원하는 16명 드림팀을 골라
default_lineup에 저장하는 대화형 로스터 선택 스크립트.

사용 예시:
  # 대화형 선택기 실행 (가장 추천)
  python scripts/select_roster.py

  # 현재 후보풀 전체 목록만 출력
  python scripts/select_roster.py --list

  # 무작위 16명 드림팀 자동 추첨 후 저장
  python scripts/select_roster.py --random

  # ID 목록으로 바로 16명 지정
  python scripts/select_roster.py --set jang_dongmin,oh_hyunmin,hong_jinho,...
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROSTER_PATH = PROJECT_ROOT / "games" / "roster.json"
STAT_KEYS = ("brain", "politics", "risk", "loyalty")


def load_roster(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"로스터 파일을 찾을 수 없습니다: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_roster(path: Path, data: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def format_player_row(idx: int, pid: str, entry: dict[str, Any], selected: bool = False) -> str:
    mark = "[V]" if selected else "[ ]"
    name = entry.get("display_name", pid)
    wins = entry.get("win_count", 0)
    s = entry.get("stats", {})
    stat_str = f"B{s.get('brain', '-')}/P{s.get('politics', '-')}/R{s.get('risk', '-')}/L{s.get('loyalty', '-')}"
    tags = ", ".join(entry.get("tags", [])[:3])
    shows = ", ".join(entry.get("shows", [])[:2])
    return f"{mark} {idx:2d}. {name:<6} ({pid:<15}) | {stat_str} | 우승:{wins} | {tags} | {shows}"


def print_lineup_balance(lineup: list[str], players: dict[str, Any]) -> None:
    print(f"\n=== 현재 선택된 라인업 ({len(lineup)}/16명) ===")
    if not lineup:
        print("(선택된 플레이어가 없습니다)")
        return

    sums = {k: 0 for k in STAT_KEYS}
    for i, pid in enumerate(lineup, start=1):
        entry = players[pid]
        s = entry.get("stats", {})
        for k in STAT_KEYS:
            sums[k] += int(s.get(k, 0))
        print(f"  P{i:02d}: {entry.get('display_name', pid)} ({pid}) - {entry.get('archetype', '')}")

    n = len(lineup)
    avgs = " / ".join(f"{k}:{sums[k]/n:.2f}" for k in STAT_KEYS)
    print(f"  평균 능력치 -> {avgs}")


def interactive_picker(data: dict[str, Any], roster_path: Path) -> None:
    players: dict[str, Any] = data["players"]
    all_ids = list(players.keys())
    selected: list[str] = [pid for pid in data.get("default_lineup", []) if pid in players][:16]

    print("=" * 84)
    print("  데블스 플랜 3 올스타 16인 드림팀 로스터 선택기")
    print("=" * 84)
    print("명령어 안내:")
    print("  - 번호 입력 (예: 1 5 12) : 해당 플레이어 추가/해제 토글")
    print("  - /list                  : 전체 64명 목록 보기")
    print("  - /find <키워드>         : 이름·출연작·태그 검색 (예: /find 지니어스, /find 정치)")
    print("  - /show                  : 현재 선택된 16명 라인업 및 평균 능력치 보기")
    print("  - /clear                 : 선택 초기화")
    print("  - /random                : 남은 자리를 무작위로 16명까지 채우기")
    print("  - /save                  : 현재 16명을 games/roster.json에 저장하고 종료")
    print("  - /quit                  : 저장 없이 종료")
    print("=" * 84)

    def show_list(filter_kw: str = "") -> None:
        kw = filter_kw.lower().strip()
        shown = 0
        for idx, pid in enumerate(all_ids, start=1):
            entry = players[pid]
            haystack = " ".join(
                [
                    pid,
                    entry.get("display_name", ""),
                    entry.get("archetype", ""),
                    " ".join(entry.get("shows", [])),
                    " ".join(entry.get("tags", [])),
                ]
            ).lower()
            if kw and kw not in haystack:
                continue
            print(format_player_row(idx, pid, entry, pid in selected))
            shown += 1
        print(f"-> 표시됨: {shown}명 | 현재 선택: {len(selected)}/16명")

    show_list()

    while True:
        try:
            raw = input(f"\n[{len(selected)}/16 선택] 입력 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n종료합니다.")
            return

        if not raw:
            continue
        if raw == "/quit":
            print("저장하지 않고 종료했습니다.")
            return
        if raw == "/list":
            show_list()
            continue
        if raw.startswith("/find"):
            kw = raw[5:].strip()
            show_list(kw)
            continue
        if raw == "/show":
            print_lineup_balance(selected, players)
            continue
        if raw == "/clear":
            selected.clear()
            print("선택을 모두 비웠습니다.")
            continue
        if raw == "/random":
            remaining = [pid for pid in all_ids if pid not in selected]
            need = max(0, 16 - len(selected))
            if need > 0 and remaining:
                picked = random.sample(remaining, min(need, len(remaining)))
                selected.extend(picked)
            print_lineup_balance(selected, players)
            continue
        if raw == "/save":
            if len(selected) != 16:
                print(f"[주의] 현재 {len(selected)}명 선택됨. 정확히 16명을 맞춰야 저장할 수 있습니다.")
                continue
            data["default_lineup"] = selected
            save_roster(roster_path, data)
            print_lineup_balance(selected, players)
            print(f"\n[저장 완료] {roster_path}의 default_lineup이 16명으로 업데이트되었습니다!")
            print("확인 명령어: python -m games.personas")
            return

        # 번호 또는 ID 토글 처리
        tokens = raw.replace(",", " ").split()
        for tok in tokens:
            pid = None
            if tok.isdigit():
                idx = int(tok)
                if 1 <= idx <= len(all_ids):
                    pid = all_ids[idx - 1]
                else:
                    print(f"[무시] 범위를 벗어난 번호: {tok}")
                    continue
            elif tok in players:
                pid = tok
            else:
                print(f"[무시] 알 수 없는 명령어/ID: {tok}")
                continue

            if pid in selected:
                selected.remove(pid)
                print(f"  (-) 해제: {players[pid].get('display_name', pid)} ({pid})")
            else:
                if len(selected) >= 16:
                    print("  [가득 참] 이미 16명이 선택되었습니다. 먼저 다른 번호를 입력해 해제하세요.")
                    break
                selected.append(pid)
                print(f"  (+) 추가: {players[pid].get('display_name', pid)} ({pid})")


def main() -> int:
    parser = argparse.ArgumentParser(description="64명 후보풀에서 16명 드림팀 로스터 선택기")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER_PATH)
    parser.add_argument("--list", action="store_true", help="전체 후보풀 목록만 출력")
    parser.add_argument("--random", action="store_true", help="무작위 16명 추첨 후 default_lineup에 저장")
    parser.add_argument("--set", type=str, help="쉼표로 구분된 16명 ID를 default_lineup에 바로 저장")
    args = parser.parse_args()

    data = load_roster(args.roster)
    players = data.get("players", {})
    all_ids = list(players.keys())

    if args.list:
        cur = set(data.get("default_lineup", []))
        for idx, pid in enumerate(all_ids, start=1):
            print(format_player_row(idx, pid, players[pid], pid in cur))
        print(f"\n총 {len(all_ids)}명")
        return 0

    if args.random:
        if len(all_ids) < 16:
            print(f"[오류] 후보풀이 16명 미만입니다 ({len(all_ids)}명).")
            return 1
        picked = random.sample(all_ids, 16)
        data["default_lineup"] = picked
        save_roster(args.roster, data)
        print_lineup_balance(picked, players)
        print(f"\n[저장 완료] 무작위 16명이 {args.roster}에 저장되었습니다.")
        return 0

    if args.set:
        picked = [x.strip() for x in args.set.split(",") if x.strip()]
        missing = [x for x in picked if x not in players]
        if missing:
            print(f"[오류] 존재하지 않는 ID: {', '.join(missing)}")
            return 1
        if len(picked) != 16:
            print(f"[오류] 정확히 16명을 입력해야 합니다 (현재 {len(picked)}명).")
            return 1
        data["default_lineup"] = picked
        save_roster(args.roster, data)
        print_lineup_balance(picked, players)
        print(f"\n[저장 완료] 지정한 16명이 {args.roster}에 저장되었습니다.")
        return 0

    interactive_picker(data, args.roster)
    return 0


if __name__ == "__main__":
    sys.exit(main())