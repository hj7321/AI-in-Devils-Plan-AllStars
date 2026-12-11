"""
경기 로그(events.jsonl)를 읽어 소요시간, 기본 통계, 그리고 무료 Gemini Flash-Lite 기반
경기 하이라이트 요약(summary.md)을 생성하는 스크립트.

사용 예시 (PowerShell):
  python scripts/summarize_match.py play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
  python scripts/summarize_match.py play_results/matches/codex-hit-stay-1/day6-main/events.jsonl --no-ai
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ROSTER_JSON = PROJECT_ROOT / "games" / "roster.json"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
PLAYER_ID_RE = re.compile(r"\bP(0[1-9]|1[0-6])\b")


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def load_name_map(log_path: Path) -> dict[str, str]:
    snap = log_path.parent / "roster_names.json"
    if snap.is_file():
        try:
            data = json.loads(snap.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data:
                return {str(k): str(v) for k, v in data.items()}
        except (OSError, ValueError):
            pass

    if ROSTER_JSON.is_file():
        try:
            data = json.loads(ROSTER_JSON.read_text(encoding="utf-8"))
            players = data.get("players", {})
            lineup = [pid for pid in data.get("default_lineup", []) if pid in players][:16]
            return {
                f"P{idx:02d}": (players[pid].get("display_name") or pid)
                for idx, pid in enumerate(lineup, start=1)
            }
        except (OSError, ValueError):
            pass
    return {}


def replace_names(text: str, name_map: dict[str, str]) -> str:
    if not text or not name_map:
        return text
    return PLAYER_ID_RE.sub(lambda m: name_map.get(m.group(0), m.group(0)), text)


def format_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}시간 {m}분 {s}초"
    if m:
        return f"{m}분 {s}초"
    return f"{s}초"


def parse_match(log_path: Path) -> dict:
    raw_lines = [line for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not raw_lines:
        raise ValueError(f"비어 있는 로그 파일입니다: {log_path}")

    rows = [json.loads(line) for line in raw_lines]
    header = rows[0]
    events = [r for r in rows[1:] if r.get("type") == "event"]
    result_row = next((r for r in reversed(rows) if r.get("type") == "result"), None)
    interrupted_row = next((r for r in reversed(rows) if r.get("type") == "interrupted"), None)

    stat = log_path.stat()
    start_ts = getattr(stat, "st_birthtime", stat.st_ctime)
    end_ts = stat.st_mtime
    elapsed_sec = max(0.0, end_ts - start_ts)

    decisions_path = log_path.with_name(log_path.stem + ".decisions.jsonl")
    model_calls = 0
    if decisions_path.is_file():
        model_calls = sum(1 for line in decisions_path.read_text(encoding="utf-8").splitlines() if line.strip())

    name_map = load_name_map(log_path)
    players = header.get("players") or []
    player_names = [name_map.get(p, p) for p in players]

    talk_counts: Counter[str] = Counter()
    note_counts: Counter[str] = Counter()
    for ev in events:
        agent = ev.get("agent_name") or ""
        kind = ev.get("msg_type") or ""
        if agent in players:
            if kind in ("public", "room", "whisper"):
                talk_counts[agent] += 1
            elif kind in ("discussion_note", "decision_note"):
                note_counts[agent] += 1

    status = "완료" if result_row else ("중단됨" if interrupted_row else "진행 중")

    return {
        "header": header,
        "events": events,
        "result": result_row,
        "status": status,
        "start_dt": datetime.fromtimestamp(start_ts),
        "end_dt": datetime.fromtimestamp(end_ts),
        "elapsed_sec": elapsed_sec,
        "model_calls": model_calls,
        "name_map": name_map,
        "players": players,
        "player_names": player_names,
        "talk_counts": talk_counts,
        "note_counts": note_counts,
    }


def build_digest_for_ai(info: dict, max_chars: int = 24000) -> str:
    """긴 로그에서 AI 요약에 필요한 핵심 사건(발언, 전략 메모, 정산, 결과)을 추려냅니다."""
    name_map = info["name_map"]
    events = info["events"]

    priority_types = {
        "public", "room", "whisper", "decision_note", "scoreboard",
        "hit_round_result", "hit_setup", "hit_choice", "hit_bet",
        "round_result", "elimination", "result",
    }

    selected: list[str] = []
    for idx, ev in enumerate(events, start=1):
        kind = ev.get("msg_type", "")
        agent = name_map.get(ev.get("agent_name", ""), ev.get("agent_name", ""))
        content = str(ev.get("content", "")).strip()
        if not content or kind == "rules":
            continue
        if '"type":"pass"' in content or '"type": "pass"' in content or "data:image/" in content:
            continue
        if len(content) > 400:
            content = content[:400] + "..."
        clean = replace_names(content, name_map)
        if kind in priority_types or "result" in kind or "score" in kind or "elim" in kind or "note" in kind:
            selected.append(f"[{idx}|{kind}|{agent}] {clean}")

    full = "\n".join(selected)
    if len(full) <= max_chars:
        return full

    head = selected[:60]
    tail = selected[-80:]
    mid_pool = selected[60:-80]
    step = max(1, len(mid_pool) // 80)
    mid = mid_pool[::step][:80]
    trimmed = "\n".join([*head, "\n... (중반 일부 생략) ...\n", *mid, "\n... (후반 진입) ...\n", *tail])
    return trimmed[:max_chars]


def call_gemini_summary(info: dict, model: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return "_(`GEMINI_API_KEY`가 없어 AI 하이라이트 요약은 생략되었습니다. `.env`를 확인하세요.)_"

    digest = build_digest_for_ai(info)
    result_text = replace_names(json.dumps(info["result"], ensure_ascii=False), info["name_map"]) if info["result"] else "미완료"

    prompt = f"""당신은 한국 두뇌 서바이벌 예능(《데블스 플랜》, 《더 지니어스》) 전문 리뷰어입니다.
아래 AI 시뮬레이션 경기 로그를 읽고, 사용자가 한눈에 경기를 복기할 수 있게 한국어로 흥미롭고 정확하게 요약해 주세요.
로그에 없는 사실은 지어내지 말고, 실제 등장한 이름·수치·사건만 사용하세요.

[경기 기본 정보]
- 게임: {info["header"].get("game", "")}
- 참가자: {", ".join(info["player_names"])}
- 상태: {info["status"]}
- 최종 결과 JSON: {result_text}

[작성 형식 (마크다운)]
### 한 줄 총평
(이 경기를 가장 잘 요약하는 1~2문장)

### 핵심 승부처 타임라인
- (초반·중반·후반의 결정적 장면 3~5개, 구체적 라운드·칩·배신·승부수 포함)

### 플레이어별 활약 & 성향 평가
- **이름**: (플레이 스타일, 주요 선택/전략, 잘한 점과 아쉬운 점을 1~2문장으로)

[경기 주요 로그]
{digest}
"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        parts = body["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")[:300]
        return f"_(Gemini 요약 호출 실패: HTTP {e.code} — {detail})_"
    except Exception as e:
        return f"_(Gemini 요약 호출 실패: {e})_"


def build_report(log_path: Path, info: dict, ai_summary: str | None) -> str:
    h = info["header"]
    name_map = info["name_map"]
    provider = h.get("provider") or "script"
    model = h.get("model") or "스크립트"
    effort = f" ({h['effort']})" if h.get("effort") else ""

    lines = [
        f"# 경기 요약 · {h.get('game', log_path.parent.name)}",
        "",
        "## 기본 정보",
        f"- **경로**: `{log_path}`",
        f"- **상태**: {info['status']}",
        f"- **참가자 ({len(info['player_names'])}명)**: {', '.join(info['player_names'])}",
        f"- **모델**: `{provider}` · `{model}`{effort}",
        f"- **시작 시각**: {info['start_dt'].strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **종료(최종 기록) 시각**: {info['end_dt'].strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **총 소요시간**: **{format_duration(info['elapsed_sec'])}** _(중단/재개 대기 시간 포함)_",
        f"- **기록 이벤트 수**: {len(info['events'])}건 · **모델 호출 수**: {info['model_calls']}회",
        "",
        "## 최종 결과",
    ]

    if info["result"]:
        res = info["result"]
        if res.get("winner"):
            w = res["winner"]
            w_str = ", ".join(name_map.get(x, x) for x in w) if isinstance(w, list) else name_map.get(w, str(w))
            lines.append(f"- **우승 / 1위**: **{w_str}**")
        if res.get("eliminated"):
            el = res["eliminated"]
            el_str = ", ".join(name_map.get(x, x) for x in el) if isinstance(el, list) else name_map.get(el, str(el))
            lines.append(f"- **탈락**: {el_str}")
        if res.get("ranking"):
            rk = res["ranking"]
            if isinstance(rk, list):
                rk_str = " → ".join(name_map.get(str(x), str(x)) for x in rk)
                lines.append(f"- **최종 순위**: {rk_str}")
        lines.append(f"- **원본 결과 요약**: `{replace_names(json.dumps(res, ensure_ascii=False), name_map)}`")
    else:
        lines.append("- 아직 경기가 끝나지 않았습니다.")

    lines.extend([
        "",
        "## 플레이어 활동량",
        "| 플레이어 | 발언 수 | 전략 메모 수 |",
        "| --- | ---: | ---: |",
    ])
    for pid in info["players"]:
        lines.append(f"| {name_map.get(pid, pid)} | {info['talk_counts'][pid]} | {info['note_counts'][pid]} |")

    if ai_summary:
        lines.extend(["", "## AI 하이라이트 요약", "", ai_summary])

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="데블스 플랜 3 경기 로그 요약기")
    parser.add_argument("log", help="events.jsonl 파일 경로")
    parser.add_argument("--no-ai", action="store_true", help="Gemini AI 요약 없이 로컬 통계/소요시간만 출력")
    parser.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help=f"요약용 Gemini 모델 (기본: {DEFAULT_GEMINI_MODEL})")
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    log_path = Path(args.log)
    if not log_path.is_file():
        print(f"파일을 찾을 수 없습니다: {log_path}", file=sys.stderr)
        sys.exit(1)

    info = parse_match(log_path)
    ai_summary = None if args.no_ai else call_gemini_summary(info, args.model)
    report = build_report(log_path, info, ai_summary)

    out_path = log_path.parent / "summary.md"
    out_path.write_text(report, encoding="utf-8")

    print(report)
    print(f"저장 완료: {out_path}")


if __name__ == "__main__":
    main()