"""Serve a local, read-only spectator view of recorded and ongoing matches, plus a local roster picker."""

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from threading import Lock
from urllib.parse import parse_qs, quote, urlsplit

from games.either_or.lay_the_grass.board import PARK_ROWS
from games.exile_match.roster import (
    collect_exile_players, collect_second_exile_players, collect_third_exile_players, collect_fourth_exile_players,
    collect_fifth_exile_players,
    collect_sixth_exile_players, collect_seventh_exile_players, collect_eighth_exile_players,
)
from games.match import (
    DAY_FIVE_MAIN, DAY_SIX_MAIN, FIRST_EXILE, SECOND_EXILE, THIRD_EXILE, FOURTH_EXILE, FIFTH_EXILE,
    SIXTH_EXILE, SEVENTH_EXILE, EIGHTH_EXILE, canonical_game_title,
)


UI = Path(__file__).with_name("ui")
ROSTER_HTML = Path(__file__).with_name("roster.html")
PROJECT_ROOT = UI.parent.parent
PLAY_RESULTS = PROJECT_ROOT / "play_results"
ROSTER_JSON = PROJECT_ROOT / "games" / "roster.json"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("dist/app.css", "text/css; charset=utf-8"),
    "/app.js": ("dist/app.js", "text/javascript; charset=utf-8"),
    "/Galmuri11-Bold.woff2": ("dist/Galmuri11-Bold.woff2", "font/woff2"),
    "/favicon.ico": ("assets/favicon.ico", "image/x-icon"),
    "/og-image.jpg": ("assets/og-image.jpg", "image/jpeg"),
}
EVENT_TYPES = {
    "scoreboard", "room_move", "public", "room", "whisper", "grass_plan", "discussion_note", "decision_note",
    "room_invite", "room_invite_response",
    "grass_tile", "grass_choices", "grass_obstacle", "grass_placement", "grass_bonus",
}
EVENT_FIELDS = ("msg_type", "agent_name", "content", "visible_to")
CASE_STAGES = ("1일차 메인 매치", "1일차 감옥 매치", "2일차 메인 매치", "2일차 감옥 매치", "3일차 메인 매치", "3일차 감옥 매치", "4일차 메인 매치", "4일차 감옥 매치", "5일차 메인 매치", "5일차 감옥 매치", "6일차 메인 매치", "6일차 감옥 매치", "7일차 결승 1경기", "7일차 결승 2경기", "7일차 결승 3경기")
EXILE_GAMES = (FIRST_EXILE, SECOND_EXILE, THIRD_EXILE, FOURTH_EXILE, FIFTH_EXILE,
               SIXTH_EXILE, SEVENTH_EXILE, EIGHTH_EXILE)


def _current_roster_name_map() -> dict[str, str]:
    name_map: dict[str, str] = {}
    if ROSTER_JSON.is_file():
        try:
            data = json.loads(ROSTER_JSON.read_text(encoding="utf-8"))
            players = data.get("players", {})
            lineup = [pid for pid in data.get("default_lineup", []) if pid in players][:16]
            for idx, pid in enumerate(lineup, start=1):
                display = players[pid].get("display_name") or pid
                name_map[f"P{idx:02d}"] = display
        except (OSError, ValueError):
            return {}
    return name_map


def _load_match_name_map(run_id: str = "") -> dict[str, str]:
    if run_id:
        log = find_matches(PLAY_RESULTS).get(run_id)
        if log is not None:
            snap = log.parent / "roster_names.json"
            if snap.is_file():
                try:
                    data = json.loads(snap.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and data:
                        return {str(k): str(v) for k, v in data.items()}
                except (OSError, ValueError):
                    pass
            current = _current_roster_name_map()
            if current:
                try:
                    snap.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                except OSError:
                    pass
            return current
    return _current_roster_name_map()


def get_match_summary(run_id: str, *, refresh: bool = False) -> dict:
    log = find_matches(PLAY_RESULTS).get(run_id)
    if log is None:
        raise FileNotFoundError(run_id)
    summary_file = log.parent / "summary.md"
    if summary_file.is_file() and not refresh:
        return {"markdown": summary_file.read_text(encoding="utf-8"), "cached": True}

    scripts_dir = str(PROJECT_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import summarize_match

    summarize_match.load_dotenv(PROJECT_ROOT / ".env")
    info = summarize_match.parse_match(log)
    ai_summary = summarize_match.call_gemini_summary(info, summarize_match.DEFAULT_GEMINI_MODEL)
    report = summarize_match.build_report(log, info, ai_summary)
    try:
        summary_file.write_text(report, encoding="utf-8")
    except OSError:
        pass
    return {"markdown": report, "cached": False}

def _load_match_title(run_id: str = "") -> str:
    if not run_id:
        return ""
    log = find_matches(PLAY_RESULTS).get(run_id)
    if log is None:
        return ""
    meta = log.parent / "match_meta.json"
    if meta.is_file():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            title = str(data.get("title") or "").strip()
            if title:
                return title
        except (OSError, ValueError):
            pass
    try:
        from datetime import datetime
        stat = log.stat()
        ts = getattr(stat, "st_birthtime", stat.st_mtime)
        return datetime.fromtimestamp(ts).strftime("%m/%d %H:%M 매치")
    except OSError:
        return run_id

def build_roster_names_js(run_id: str = "") -> bytes:
    """Serve a lightweight DOM text replacer that displays real roster names instead of P01~P16."""
    name_map = _load_match_name_map(run_id)
    match_title = _load_match_title(run_id)

    script = rf"""(function() {{
  const NAME_MAP = {json.dumps(name_map, ensure_ascii=False)};
  let CURRENT_TITLE = {json.dumps(match_title, ensure_ascii=False)};
  if (!Object.keys(NAME_MAP).length) return;
  const PATTERN = /\bP(0[1-9]|1[0-6])\b/g;

  function replaceTextNode(node) {{
    const raw = node.nodeValue;
    if (!raw || !PATTERN.test(raw)) return;
    PATTERN.lastIndex = 0;
    const next = raw.replace(PATTERN, (m) => NAME_MAP[m] || m);
    if (next !== raw) node.nodeValue = next;
  }}

  function walk(root) {{
    if (!root) return;
    if (root.nodeType === Node.TEXT_NODE) {{
      replaceTextNode(root);
      return;
    }}
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    const tag = root.tagName;
    if (tag === "SCRIPT" || tag === "STYLE" || tag === "TEXTAREA" || tag === "INPUT") return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let curr;
    while ((curr = walker.nextNode())) replaceTextNode(curr);
  }}

  const observer = new MutationObserver((mutations) => {{
    for (const m of mutations) {{
      if (m.type === "characterData") replaceTextNode(m.target);
      else for (const added of m.addedNodes) walk(added);
    }}
  }});

  function start() {{
    walk(document.body);
    observer.observe(document.body, {{ childList: true, subtree: true, characterData: true }});
  }}

  function renderMarkdown(md) {{
    const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    const inline = (s) => esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code style=\"background:#0b0d13;padding:1px 5px;border-radius:4px;font-size:12px\">$1</code>")
      .replace(/_\((.+?)\)_/g, "<em style=\"color:#98a2b3\">($1)</em>");
    const lines = md.split(/\r?\n/);
    let html = "";
    let inUl = false;
    let inTable = false;
    for (let i = 0; i < lines.length; i++) {{
      const line = lines[i].trim();
      if (!line) {{
        if (inUl) {{ html += "</ul>"; inUl = false; }}
        if (inTable) {{ html += "</tbody></table>"; inTable = false; }}
        continue;
      }}
      if (line.startsWith("|") && line.endsWith("|")) {{
        if (inUl) {{ html += "</ul>"; inUl = false; }}
        const cells = line.slice(1, -1).split("|").map(c => c.trim());
        if (cells.every(c => /^-+:?$/.test(c))) continue;
        if (!inTable) {{
          html += "<table style=\"width:100%;border-collapse:collapse;margin:10px 0;font-size:13px\"><thead><tr>" +
            cells.map(c => `<th style="text-align:left;padding:6px 8px;border-bottom:1px solid #2c3347;color:#f4d29b">${{inline(c)}}</th>`).join("") +
            "</tr></thead><tbody>";
          inTable = true;
        }} else {{
          html += "<tr>" + cells.map(c => `<td style="padding:6px 8px;border-bottom:1px solid #1f2535">${{inline(c)}}</td>`).join("") + "</tr>";
        }}
        continue;
      }}
      if (inTable) {{ html += "</tbody></table>"; inTable = false; }}
      if (line.startsWith("### ")) {{
        if (inUl) {{ html += "</ul>"; inUl = false; }}
        html += `<h3 style="margin:14px 0 6px;font-size:15px;color:#f4d29b">${{inline(line.slice(4))}}</h3>`;
      }} else if (line.startsWith("## ")) {{
        if (inUl) {{ html += "</ul>"; inUl = false; }}
        html += `<h2 style="margin:18px 0 8px;font-size:16px;color:#eef1f7;border-bottom:1px solid #2c3347;padding-bottom:4px">${{inline(line.slice(3))}}</h2>`;
      }} else if (line.startsWith("# ")) {{
        if (inUl) {{ html += "</ul>"; inUl = false; }}
        html += `<h1 style="margin:0 0 12px;font-size:19px;color:#f4d29b">${{inline(line.slice(2))}}</h1>`;
      }} else if (line.startsWith("- ")) {{
        if (!inUl) {{ html += "<ul style=\"margin:6px 0 10px;padding-left:20px;line-height:1.6\">"; inUl = true; }}
        html += `<li style="margin:4px 0">${{inline(line.slice(2))}}</li>`;
      }} else {{
        if (inUl) {{ html += "</ul>"; inUl = false; }}
        html += `<p style="margin:6px 0;line-height:1.65">${{inline(line)}}</p>`;
      }}
    }}
    if (inUl) html += "</ul>";
    if (inTable) html += "</tbody></table>";
    return html;
  }}

  function mountSummaryUI() {{
    const runId = new URLSearchParams(window.location.search).get("run");
    if (!runId || document.getElementById("dp-summary-btn")) return;

    const btn = document.createElement("button");
    btn.id = "dp-summary-btn";
    btn.type = "button";
    btn.textContent = "✨ 경기 요약";
    Object.assign(btn.style, {{
      padding: "5px 11px",
      borderRadius: "6px",
      border: "1px solid #f4d29b",
      background: "rgba(244, 210, 155, 0.14)",
      color: "#f4d29b",
      fontSize: "12px",
      fontWeight: "700",
      cursor: "pointer",
      whiteSpace: "nowrap",
    }});

    const modal = document.createElement("dialog");
    modal.id = "dp-summary-modal";
    Object.assign(modal.style, {{
      width: "min(760px, 92vw)",
      maxHeight: "82vh",
      background: "#141821",
      color: "#eef1f7",
      border: "1px solid #3a4258",
      borderRadius: "12px",
      padding: "0",
      boxShadow: "0 20px 60px rgba(0,0,0,0.65)",
    }});
    modal.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:14px 18px;border-bottom:1px solid #2c3347;background:#171b24;position:sticky;top:0">
        <strong style="font-size:15px;color:#f4d29b">✨ 경기 요약 · 소요시간 &amp; 하이라이트</strong>
        <div style="display:flex;gap:8px;align-items:center">
          <button id="dp-summary-refresh" type="button" style="padding:4px 10px;border-radius:6px;border:1px solid #3a4258;background:#1d2230;color:#d0d7e6;font-size:12px;cursor:pointer">다시 요약</button>
          <button id="dp-summary-close" type="button" style="padding:4px 10px;border-radius:6px;border:1px solid #3a4258;background:#1d2230;color:#eef1f7;font-size:13px;cursor:pointer">✕</button>
        </div>
      </div>
      <div id="dp-summary-body" style="padding:18px 20px;overflow-y:auto;max-height:calc(82vh - 56px);font-size:14px"></div>
    `;
    document.body.appendChild(modal);

    const bodyEl = modal.querySelector("#dp-summary-body");
    const refreshBtn = modal.querySelector("#dp-summary-refresh");
    modal.querySelector("#dp-summary-close").onclick = () => modal.close();
    modal.addEventListener("click", (e) => {{ if (e.target === modal) modal.close(); }});

    async function loadSummary(forceRefresh = false) {{
      bodyEl.innerHTML = "<p style=\"color:#98a2b3\">경기 로그를 분석하고 요약하는 중입니다... (첫 생성 시 5~10초 정도 걸릴 수 있습니다)</p>";
      refreshBtn.disabled = true;
      try {{
        const q = `/api/summary?run=${{encodeURIComponent(runId)}}${{forceRefresh ? "&refresh=1" : ""}}`;
        const res = await fetch(q);
        if (!res.ok) throw new Error(await res.text());
        const data = await res.json();
        bodyEl.innerHTML = renderMarkdown(data.markdown || "요약 내용이 없습니다.");
      }} catch (err) {{
        bodyEl.innerHTML = `<p style="color:#f87171">요약 불러오기 실패: ${{err.message}}</p>`;
      }} finally {{
        refreshBtn.disabled = false;
      }}
    }}

    btn.onclick = () => {{ modal.showModal(); loadSummary(false); }};
    refreshBtn.onclick = () => loadSummary(true);

    const tryAttach = () => {{
      const mastLinks = document.querySelector(".mast-links");
      if (mastLinks) {{
        mastLinks.prepend(btn);
        return true;
      }}
      return false;
    }};
    if (!tryAttach()) {{
      const obs = new MutationObserver(() => {{ if (tryAttach()) obs.disconnect(); }});
      obs.observe(document.body, {{ childList: true, subtree: true }});
    }}
  }}

  function mountTitleEditor() {{
    const runId = new URLSearchParams(window.location.search).get("run");
    if (!runId || !CURRENT_TITLE) return;
    const DEFAULT_TITLES = new Set([
      "플래그십 모델들이 겨룹니다.",
      "빠르고 가벼운 모델이 겨룹니다.",
      "다양한 종류의 모델이 겨룹니다.",
      "스크립트 실행",
      "Flagship models compete.",
      "Fast, lightweight models compete.",
      "Different models compete.",
      "Scripted run",
    ]);

    const cancelModal = document.createElement("dialog");
    cancelModal.id = "dp-title-cancel-modal";
    Object.assign(cancelModal.style, {{
      width: "min(340px, 90vw)",
      background: "#141821",
      color: "#eef1f7",
      border: "1px solid #3a4258",
      borderRadius: "12px",
      padding: "20px",
      boxShadow: "0 20px 60px rgba(0,0,0,0.7)",
      textAlign: "center",
    }});
    cancelModal.innerHTML = `
      <p style="margin:0 0 18px;font-size:15px;font-weight:600;line-height:1.5">제목 수정을 취소하겠습니까?</p>
      <div style="display:flex;justify-content:center;gap:10px">
        <button id="dp-cancel-yes" type="button" style="padding:7px 20px;border-radius:6px;border:1px solid #f4d29b;background:#f4d29b;color:#14171f;font-size:13px;font-weight:700;cursor:pointer">예</button>
        <button id="dp-cancel-no" type="button" style="padding:7px 20px;border-radius:6px;border:1px solid #3a4258;background:#1d2230;color:#eef1f7;font-size:13px;font-weight:600;cursor:pointer">아니오</button>
      </div>
    `;
    document.body.appendChild(cancelModal);

    const tryPatch = () => {{
      if (document.getElementById("dp-title-edit-btn")) return true;
      const candidates = document.querySelectorAll("body *");
      for (const el of candidates) {{
        if (el.children.length > 0 || el.tagName === "SCRIPT" || el.tagName === "STYLE") continue;
        const txt = (el.textContent || "").trim();
        if (!DEFAULT_TITLES.has(txt)) continue;

        Object.assign(el.style, {{
          display: "inline-flex",
          alignItems: "center",
          gap: "8px",
          flexWrap: "wrap",
        }});

        let isEditing = false;

        const textSpan = document.createElement("span");
        textSpan.id = "dp-custom-title-text";
        textSpan.textContent = CURRENT_TITLE;
        Object.assign(textSpan.style, {{ lineHeight: "1.2" }});

        const inputEl = document.createElement("input");
        inputEl.id = "dp-custom-title-input";
        inputEl.type = "text";
        inputEl.value = CURRENT_TITLE;
        Object.assign(inputEl.style, {{
          display: "none",
          background: "#0f1117",
          color: "#f4d29b",
          border: "1px solid #f4d29b",
          borderRadius: "5px",
          padding: "3px 8px",
          fontSize: "inherit",
          fontFamily: "inherit",
          fontWeight: "inherit",
          lineHeight: "1.2",
          minWidth: "180px",
          outline: "none",
        }});

        const editBtn = document.createElement("button");
        editBtn.id = "dp-title-edit-btn";
        editBtn.type = "button";
        editBtn.textContent = "✏️ 제목 수정";
        const styleIdle = () => Object.assign(editBtn.style, {{
          padding: "3px 9px",
          borderRadius: "5px",
          border: "1px solid rgba(244, 210, 155, 0.45)",
          background: "rgba(244, 210, 155, 0.12)",
          color: "#f4d29b",
          fontSize: "11px",
          fontWeight: "700",
          lineHeight: "1.2",
          cursor: "pointer",
        }});
        const styleEditing = () => Object.assign(editBtn.style, {{
          padding: "3px 10px",
          borderRadius: "5px",
          border: "1px solid #f4d29b",
          background: "#f4d29b",
          color: "#14171f",
          fontSize: "11px",
          fontWeight: "700",
          lineHeight: "1.2",
          cursor: "pointer",
        }});
        styleIdle();

        function enterEdit() {{
          isEditing = true;
          textSpan.style.display = "none";
          inputEl.value = CURRENT_TITLE;
          inputEl.style.display = "inline-block";
          editBtn.textContent = "수정 완료";
          styleEditing();
          inputEl.focus();
          inputEl.setSelectionRange(inputEl.value.length, inputEl.value.length);
        }}

        function exitEdit(revert = false) {{
          isEditing = false;
          if (revert) inputEl.value = CURRENT_TITLE;
          textSpan.textContent = CURRENT_TITLE;
          inputEl.style.display = "none";
          textSpan.style.display = "inline";
          editBtn.textContent = "✏️ 제목 수정";
          styleIdle();
        }}

        async function saveTitle() {{
          const trimmed = inputEl.value.trim();
          editBtn.disabled = true;
          try {{
            const res = await fetch("/api/match-title", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json" }},
              body: JSON.stringify({{ run: runId, title: trimmed }}),
            }});
            if (!res.ok) throw new Error(await res.text());
            const data = await res.json();
            CURRENT_TITLE = data.title || CURRENT_TITLE;
            exitEdit(false);
          }} catch (e) {{
            window.alert("제목 저장 실패: " + e.message);
          }} finally {{
            editBtn.disabled = false;
          }}
        }}

        editBtn.onclick = (e) => {{
          e.stopPropagation();
          if (!isEditing) enterEdit();
          else saveTitle();
        }};

        inputEl.addEventListener("keydown", (e) => {{
          if (e.key === "Enter") {{ e.preventDefault(); saveTitle(); }}
          else if (e.key === "Escape") {{ e.preventDefault(); if (!cancelModal.open) cancelModal.showModal(); }}
        }});

        document.addEventListener("mousedown", (e) => {{
          if (!isEditing || cancelModal.open) return;
          if (el.contains(e.target) || cancelModal.contains(e.target)) return;
          e.preventDefault();
          cancelModal.showModal();
        }}, true);

        cancelModal.querySelector("#dp-cancel-yes").onclick = () => {{
          cancelModal.close();
          exitEdit(true);
        }};
        cancelModal.querySelector("#dp-cancel-no").onclick = () => {{
          cancelModal.close();
          inputEl.focus();
        }};

        el.textContent = "";
        el.appendChild(textSpan);
        el.appendChild(inputEl);
        el.appendChild(editBtn);
        return true;
      }}
      return false;
    }};

    if (!tryPatch()) {{
      const obs = new MutationObserver(() => {{ if (tryPatch()) obs.disconnect(); }});
      obs.observe(document.body, {{ childList: true, subtree: true }});
    }}
  }}

  function boot() {{
    start();
    mountSummaryUI();
    mountTitleEditor();
  }}

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
}})();
"""
    return script.encode("utf-8")


HIDDEN_RUN_PREFIXES = (
    "all-luna-16",
    "all-sol-16",
    "luna-8-terra-5-sol-3",
)
_case_catalog_lock = Lock()
_case_catalog_cache: dict[Path, tuple[tuple[tuple[str, int, int, int, int], ...], list[dict]]] = {}


def _is_hidden_run(rel_id: str) -> bool:
    parts = rel_id.split("/")
    folder = parts[1] if len(parts) >= 2 and parts[0] == "matches" else parts[0]
    return any(folder.startswith(prefix) for prefix in HIDDEN_RUN_PREFIXES)


def find_matches(root: Path) -> dict[str, Path]:
    logs = []
    if root.is_symlink():
        return {}
    for pattern in ("*/events.jsonl", "matches/*/events.jsonl", "matches/*/*/events.jsonl"):
        for log in root.glob(pattern):
            if any(path.is_symlink() for path in (log, *log.parents) if path != root and root in path.parents):
                continue
            rel_id = log.parent.relative_to(root).as_posix()
            if _is_hidden_run(rel_id):
                continue
            try:
                if log.is_file():
                    logs.append((log.stat().st_mtime_ns, log))
            except FileNotFoundError:
                continue
    return {log.parent.relative_to(root).as_posix(): log for _, log in sorted(logs, reverse=True)}


def read_match_header(log: Path) -> dict | None:
    try:
        with log.open("rb") as stream:
            line = stream.readline()
        header = json.loads(line) if line.endswith(b"\n") else None
    except (OSError, ValueError):
        return None
    if isinstance(header, dict) and isinstance(header.get("game"), str):
        header["game"] = canonical_game_title(header["game"])
        return header
    return None


def match_catalog(root: Path) -> list[dict]:
    return [
        {"id": run_id, "game": header["game"], "has_model": bool(header.get("model"))}
        for run_id, log in find_matches(root).items()
        if (header := read_match_header(log)) is not None
    ]


def match_status(log: Path) -> str:
    try:
        with log.open("rb") as stream:
            end = stream.seek(0, 2)
            tail = b""
            while end:
                start = max(0, end - 4096)
                stream.seek(start)
                tail = stream.read(end - start) + tail
                rows = tail.split(b"\n")[int(start > 0):-1]
                if row := next((line for line in reversed(rows) if line.strip()), None):
                    event = json.loads(row)
                    if isinstance(event, dict):
                        if event.get("type") == "result":
                            return "complete"
                        if event.get("type") == "interrupted":
                            return "interrupted"
                    break
                end = start
    except (OSError, ValueError):
        pass
    return "in_progress"


def source_paths(root: Path, previous: object) -> tuple[Path, ...]:
    if not isinstance(previous, str) or not previous:
        return ()
    source = Path(previous)
    try:
        return source.resolve(), (root.parent / source).resolve(), (root / source).resolve()
    except (OSError, RuntimeError, ValueError):
        return ()


def exile_sources(root: Path, header: dict, logs, *, previous_exile: Path | None = None) -> list[Path]:
    game = canonical_game_title(header.get("game", ""))
    if game not in EXILE_GAMES or any(key in header for key in ("from_main", "from_prison")):
        raise ValueError("Expected an exile match with from_matches source links.")
    links = header.get("from_matches")
    if not isinstance(links, list) or not links:
        raise ValueError("An exile match needs a from_matches source prefix.")
    available = {path.resolve() for path in logs}
    sources = []
    for link in links:
        path = next((path for path in source_paths(root, link) if path in available), None)
        if path is None:
            raise ValueError("Exile sources must point to this campaign's recorded matches.")
        sources.append(path)
    if any(match_status(path) != "complete" for path in sources):
        raise ValueError("Exile sources must be completed matches.")
    if game == FIRST_EXILE:
        if "from_exile" in header:
            raise ValueError("The first exile match cannot have a previous exile match.")
        players = collect_exile_players(sources)
    else:
        if (previous_exile is None or previous_exile.resolve() not in source_paths(root, header.get("from_exile"))):
            raise ValueError("The exile match must point to this campaign's preceding exile match.")
        collectors = {SECOND_EXILE: collect_second_exile_players, THIRD_EXILE: collect_third_exile_players,
                      FOURTH_EXILE: collect_fourth_exile_players, FIFTH_EXILE: collect_fifth_exile_players,
                      SIXTH_EXILE: collect_sixth_exile_players, SEVENTH_EXILE: collect_seventh_exile_players,
                      EIGHTH_EXILE: collect_eighth_exile_players}
        if game == FIFTH_EXILE and not header.get("exile_schedule"):
            players = collect_fifth_exile_players(previous_exile, sources, legacy=True)
        else:
            players = collectors[game](previous_exile, sources)
    if header.get("players") != players:
        raise ValueError("The exile roster must match the campaign's entrants and survivors in source order.")
    return sources


def model_counts(header: dict) -> list[dict]:
    roster = header.get("players")
    default = (header.get("model"), header.get("effort"))
    enabled = header.get("model_players")
    if default[0] and enabled is None:
        return [{"model": default[0], "effort": default[1], "count": None}]
    players = set(enabled or ()) if default[0] else set()
    overrides = header.get("model_overrides") or {}
    provider = header.get("provider") if any(config.get("provider") for config in overrides.values()) else None
    image_overrides = header.get("image_model_overrides") or {}
    counts = Counter({(provider, *default, None, False): 0})
    for player in roster or enabled or ():
        guest = player == "G01"
        if player not in players:
            counts[None, None, None, None, guest] += 1
            continue
        override = overrides.get(player)
        model, effort = (override["model"], override.get("effort")) if override else default
        player_provider = override.get("provider", provider) if override else provider
        default_image = header.get("image_model") if player_provider == provider else None
        image_model = image_overrides.get(player, default_image) if image_overrides or provider else None
        counts[player_provider, model, effort, image_model if image_model != model else None, guest] += 1
    return [{"model": model, "effort": effort, "count": count,
             **({"provider": player_provider} if player_provider else {}),
             **({"image_model": image_model} if image_model else {}),
             **({"guest": True} if guest else {})}
            for (player_provider, model, effort, image_model, guest), count in counts.items() if count]


def case_catalog(root: Path) -> list[dict]:
    found = find_matches(root)
    fingerprint_items = []
    for run_id, log in found.items():
        try:
            st = log.stat()
            meta_p = log.parent / "match_meta.json"
            snap_p = log.parent / "roster_names.json"
            meta_mt = meta_p.stat().st_mtime_ns if meta_p.is_file() else 0
            snap_mt = snap_p.stat().st_mtime_ns if snap_p.is_file() else 0
            fingerprint_items.append((run_id, st.st_mtime_ns, st.st_size, meta_mt, snap_mt))
        except OSError:
            continue
    fingerprint = tuple(fingerprint_items)

    with _case_catalog_lock:
        cached = _case_catalog_cache.get(root)
        if cached is not None and cached[0] == fingerprint:
            return cached[1]

    records = {}
    exile_records = {}
    for run_id, log in found.items():
        header = read_match_header(log)
        if header is None:
            continue
        if header["game"] in EXILE_GAMES:
            destination = exile_records
        elif header["game"].split(" · ", 1)[0] in CASE_STAGES:
            destination = records
        else:
            continue
        try:
            stat = log.stat()
            started_at = int(getattr(stat, "st_birthtime", stat.st_mtime) * 1000)
            destination[run_id] = (log.resolve(), header, started_at, match_status(log))
        except (OSError, RuntimeError, ValueError):
            continue

    by_path = {path: run_id for run_id, (path, _, _, _) in records.items()}
    children: dict[str, list[str]] = {}
    earlier_main: dict[str, str | None] = {}
    dual_sources = {*CASE_STAGES[2:12:2], CASE_STAGES[12]}

    def source_run(source: object) -> str | None:
        return next((by_path[path] for path in source_paths(root, source) if path in by_path), None)

    for run_id, (_, header, _, _) in records.items():
        main = source_run(header.get("from_main"))
        stage = header["game"].split(" · ", 1)[0]
        if stage in CASE_STAGES[13:]:
            parent = source_run(header.get("from_match"))
        elif stage in dual_sources:
            earlier_main[run_id] = main
            parent = source_run(header.get("from_prison"))
        else:
            parent = main
        if parent is not None:
            children.setdefault(parent, []).append(run_id)

    def _read_match_extras(run_id, header):
        log_rec = records.get(run_id) or exile_records.get(run_id)
        name_map = {}
        custom_title = ""
        if log_rec is not None:
            log_dir = log_rec[0].parent
            snap = log_dir / "roster_names.json"
            if snap.is_file():
                try:
                    data = json.loads(snap.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        name_map = {str(k): str(v) for k, v in data.items()}
                except (OSError, ValueError):
                    pass
            meta = log_dir / "match_meta.json"
            if meta.is_file():
                try:
                    mdata = json.loads(meta.read_text(encoding="utf-8"))
                    if isinstance(mdata, dict):
                        custom_title = str(mdata.get("title") or "").strip()
                except (OSError, ValueError):
                    pass
        if not name_map:
            name_map = _current_roster_name_map()
        raw_players = header.get("players") or []
        player_names = [name_map.get(p, p) for p in raw_players]
        return player_names, custom_title

    def summary(run_id, header, status):
        counts = model_counts(header)
        player_names, custom_title = _read_match_extras(run_id, header)
        match = {"id": run_id, "game": header["game"], "status": status,
                 "model_counts": counts, "player_names": player_names}
        if custom_title:
            match["custom_title"] = custom_title
        image_model = header.get("image_model")
        if (image_model and image_model != header.get("model") and not header.get("image_model_overrides")
                and not any(group.get("provider") for group in counts)):
            match["image_model"] = image_model
        return match

    def chain(run_id: str, stage: int, previous: str | None = None) -> list[dict]:
        _, header, _, status = records[run_id]
        match = summary(run_id, header, status)
        path = [match]
        if stage == len(CASE_STAGES) - 1 or status != "complete":
            return path
        next_stage = CASE_STAGES[stage + 1]
        branches = (chain(child, stage + 1, run_id) for child in children.get(run_id, [])
                    if records[child][1]["game"].split(" · ", 1)[0] == next_stage
                    and (next_stage not in dual_sources or earlier_main.get(child) == previous))
        path.extend(max(branches, key=lambda branch: (len(branch), sum(match["status"] == "complete" for match in branch)),
                        default=[]))
        return path

    cases = []
    for run_id, (_, header, started_at, status) in sorted(records.items(), key=lambda item: item[1][2], reverse=True):
        if header["game"].split(" · ", 1)[0] != CASE_STAGES[0]:
            continue
        model = header.get("model") if header.get("model_players") != [] else None
        cases.append({
            "id": run_id, "started_at": started_at, "matches": chain(run_id, 0), "model": model,
            **{key: header[key] for key in ("provider", "effort", "image_model", "model_overrides") if header.get(key)},
        })
    exile_paths = {record[0] for record in exile_records.values()}
    for run_id, (_, header, _, status) in exile_records.items():
        try:
            previous = next((path for path in source_paths(root, header.get("from_exile")) if path in exile_paths), None)
            sources = exile_sources(root, header, by_path, previous_exile=previous)
            source_ids = [by_path[path] for path in sources]
            case = next((case for case in cases
                         if [match["id"] for match in case["matches"][:len(source_ids)]] == source_ids), None)
            if case is not None:
                match = summary(run_id, header, status)
                match["after"] = source_ids[-1]
                case.setdefault("exile_matches", []).append(match)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError):
            continue
    for case in cases:
        if "exile_matches" in case:
            case["exile_matches"].sort(key=lambda match: EXILE_GAMES.index(match["game"]))

    included_ids = {
        match["id"]
        for case in cases
        for match in (*case.get("matches", ()), *case.get("exile_matches", ()))
    }
    for source_map, is_exile in ((records, False), (exile_records, True)):
        for run_id, (_, header, started_at, status) in sorted(source_map.items(), key=lambda item: item[1][2], reverse=True):
            if run_id in included_ids:
                continue
            model = header.get("model") if header.get("model_players") != [] else None
            entry = summary(run_id, header, status)
            cases.append({
                "id": run_id, "started_at": started_at,
                "matches": [] if is_exile else [entry],
                **({"exile_matches": [entry]} if is_exile else {}),
                "model": model,
                **{key: header[key] for key in ("provider", "effort", "image_model", "model_overrides") if header.get(key)},
            })

    selected = cases
    seen = set()
    for case in sorted(selected, key=lambda case: (
            len(case["matches"]), sum(match["status"] == "complete" for match in case["matches"]),
            len(case.get("exile_matches", []))), reverse=True):
        first_id = case["id"]
        log_record = records.get(first_id) or exile_records.get(first_id)
        if log_record is None:
            continue
        opening = sha256(log_record[0].read_bytes()).digest()
        if opening in seen:
            case["superseded"] = True
        seen.add(opening)

    with _case_catalog_lock:
        _case_catalog_cache[root] = (fingerprint, selected)
    return selected


def next_match(root: Path, logs: dict[str, Path], run_id: str) -> dict | None:
    current = logs[run_id].resolve()
    current_header = read_match_header(current)
    if current_header and current_header["game"] in EXILE_GAMES:
        stage = EXILE_GAMES.index(current_header["game"])
        if stage + 1 == len(EXILE_GAMES):
            for candidate, log in logs.items():
                header = read_match_header(log)
                if (header and header["game"] == DAY_SIX_MAIN
                        and current in source_paths(root, header.get("from_returnee"))):
                    return {"id": candidate, "game": header["game"]}
            return None
        for candidate, log in logs.items():
            header = read_match_header(log)
            if not header or header["game"] != EXILE_GAMES[stage + 1]:
                continue
            try:
                exile_sources(root, header, logs.values(), previous_exile=current)
            except (OSError, RuntimeError, ValueError, KeyError, TypeError):
                continue
            return {"id": candidate, "game": header["game"]}
        return None
    for candidate, log in logs.items():
        if candidate == run_id or (header := read_match_header(log)) is None:
            continue
        if header["game"] in EXILE_GAMES:
            continue
        previous = header.get("from_match") or header.get("from_prison") or header.get("from_main")
        if current in source_paths(root, previous):
            return {"id": candidate, "game": header["game"]}
    return None


def read_translations(log: Path) -> tuple[dict, str | None]:
    path = log.with_name("events.en.jsonl")
    if path.is_symlink():
        return {}, None
    try:
        data = path.read_bytes()
    except OSError:
        return {}, None
    translations = {}
    for line in data.split(b"\n")[:-1]:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or type(row.get("turn")) is not int:
            continue
        text = row.get("text")
        fields = row.get("fields")
        if isinstance(text, str) and text:
            translations[row["turn"]] = {"text": text}
        elif isinstance(fields, dict) and fields:
            translations[row["turn"]] = {"fields": fields}
    return translations, sha256(data).hexdigest() if translations else None


_symmetry_render_lock = Lock()


@lru_cache(maxsize=16)
def _symmetry_puzzles(seed, pack="broadcast"):
    from games.exile_match.symmetry.puzzles import make_puzzles

    puzzles = make_puzzles(seed) if pack == "broadcast" else make_puzzles(seed, pack=pack)
    return {puzzle["id"]: puzzle for puzzle in puzzles}


@lru_cache(maxsize=4096)
def _korean_symmetry_image(seed, color, placements, original_id, common_scale=False, workbench=False, axis=None,
                           pack="broadcast"):
    from games.exile_match.symmetry.puzzles import board, piece_atlas

    with _symmetry_render_lock:
        try:
            if color == "tutorial":
                from games.exile_match.symmetry.tutorial import tutorial_image

                render = tutorial_image
            else:
                puzzle = _symmetry_puzzles(seed, pack)[color]
                if placements is None:
                    render = lambda **kwargs: piece_atlas(puzzle, common_scale=True, **kwargs) if common_scale else piece_atlas(puzzle, **kwargs)
                else:
                    placed = [dict(zip(("piece", "x", "y", "rotation"), value, strict=True)) for value in placements]
                    if workbench:
                        from games.exile_match.symmetry.workbench import workbench_image

                        render = lambda **kwargs: workbench_image(puzzle, placed, axis=axis, **kwargs)
                    else:
                        render = lambda **kwargs: board(puzzle, placed, detailed=True, **kwargs)
            english = render()
            if english["id"] != original_id and color != "tutorial" and placements is None and not common_scale:
                from games.exile_match.symmetry.workbench import measurement_atlas

                render = lambda **kwargs: measurement_atlas(puzzle, **kwargs)
                english = render()
            if english["id"] != original_id:
                return None
            return render(language="ko")
        except (KeyError, TypeError, ValueError):
            return None


def _localize_symmetry_images(content, kind, seed, pack="broadcast"):
    data = json.loads(content)
    changed = False
    if kind == "sym_tutorial":
        seed = None

    def localize(image, color, placements=None, *, common_scale=False, workbench=False, axis=None):
        nonlocal changed
        if not isinstance(image, dict) or not isinstance(image.get("id"), str):
            return image
        try:
            key = None if placements is None else tuple(
                (value["piece"], value["x"], value["y"], value["rotation"]) for value in placements)
            localized = (_korean_symmetry_image(seed, color, key, image["id"], common_scale, True, axis, pack=pack) if workbench else
                         _korean_symmetry_image(seed, color, key, image["id"], common_scale, pack=pack))
        except (KeyError, TypeError, ValueError):
            return image
        if localized is None:
            return image
        changed = True
        return {**image, **localized}

    if kind == "sym_tutorial":
        data["board"] = localize(data["board"], "tutorial")
    elif kind in ("sym_puzzles", "sym_tools"):
        for puzzle in data["puzzles"]:
            if "board" in puzzle:
                puzzle["board"] = localize(puzzle["board"], puzzle["id"], ())
            if "details" in puzzle:
                puzzle["details"] = localize(puzzle["details"], puzzle["id"])
            if "overview" in puzzle:
                puzzle["overview"] = localize(puzzle["overview"], puzzle["id"], common_scale=True)
    else:
        workspaces = [data] if kind == "sym_board" else data["boards"].values()
        for working in workspaces:
            for color, image in working["boards"].items():
                working["boards"][color] = localize(image, color, working["placements"][color])
            for color, image in working.get("workbenches", {}).items():
                working["workbenches"][color] = localize(image, color, working["placements"][color],
                                                       workbench=True, axis=working.get("axes", {}).get(color))
    return json.dumps(data, ensure_ascii=False) if changed else content


_hidden_word_display_lock = Lock()


@lru_cache(maxsize=1)
def _hidden_word_display_vectors():
    from games.hidden_word.vectors import load_legacy_vectors

    return load_legacy_vectors()


def _hidden_word_display_projection(rows):
    events = [row for row in rows[1:] if row.get("type") == "event"]
    setup_event = next((event for event in events if event.get("msg_type") == "word_setup"), None)
    if setup_event is None:
        return {}
    setup = json.loads(setup_event["content"])
    if (not isinstance(setup, dict) or setup.get("version") != 2 or "score_display" in setup
            or setup.get("reveal_rule") != "nearest_noun_ratio_v1"
            or setup.get("hint_filter") != "same_as_nearest" or setup.get("score_mode") != "fasttext"
            or not isinstance(setup.get("scorer"), dict)
            or setup["scorer"].get("id") != "fasttext-cc-ko-300"):
        return {}
    try:
        from games.hidden_word.vectors import normalized_score

        with _hidden_word_display_lock:
            vectors = _hidden_word_display_vectors()
            if setup["scorer"] != vectors.metadata:
                return {}
            secrets = {}
            for event in events:
                if event.get("msg_type") == "word_secret":
                    secret = json.loads(event["content"])
                    secrets[secret["round"], secret["setter"]] = secret["word"]
            projected = {}
            for event in events:
                kind = event.get("msg_type")
                if kind not in {"word_hint", "word_similarity", "word_clue"}:
                    continue
                data = json.loads(event["content"])
                if "score_display" in data:
                    return {}
                if data.get("similarity") is not None:
                    secret = secrets[data["round"], data["setter"]]
                    maximum = vectors.nearest(secret)["similarity"]
                    data["similarity"] = normalized_score(data["similarity"], maximum)
                data.update(score_display="nearest_noun_99_9", score_ceiling=99.9)
                projected[id(event)] = json.dumps(data, ensure_ascii=False)
    except (OSError, ValueError, RuntimeError, ImportError, KeyError):
        return {}
    setup.update(score_display="nearest_noun_99_9", score_ceiling=99.9, display_projection="raw_cosine_v1")
    projected[id(setup_event)] = json.dumps(setup, ensure_ascii=False)
    for event in events:
        if event.get("msg_type") == "rules":
            rules = event["content"].replace("유사도는 모든 참가자에게 같은 사전학습 모델의\n", "").replace(
                "fastText 코사인 유사도 × 100을 적용합니다. 음수도 그대로 표시하며 원시 점수를 변환하지 않습니다.",
                "정답을 제외한 최근접 일반명사를 99.9점으로 놓고 보정합니다.",
            ).replace("최근접 일반명사 유사도의 95%를 초과하면", "보정 점수가 95점을 초과하면")
            if "정답을 제외한 최근접 일반명사를 99.9점으로 놓고 보정합니다." not in rules:
                rules += "\n정답을 제외한 최근접 일반명사를 99.9점으로 놓고 보정합니다."
            projected[id(event)] = rules + "\n웹 표시만 보정하며 기록된 공개 판정과 경기 진행은 유지합니다."
    return projected


def read_match(log: Path, *, language: str = "ko") -> dict:
    rows = [json.loads(line) for line in log.read_bytes().split(b"\n")[:-1] if line.strip()]
    if not rows:
        return {"steps": []}
    header = rows[0]
    full_match = "game" in header
    game = canonical_game_title(header["game"]) if full_match else None
    projection = _hidden_word_display_projection(rows) if game == DAY_FIVE_MAIN else {}
    translations, version = read_translations(log) if language == "en" else ({}, None)
    translated = {"translation_version": version} if version else {}
    symmetry_seed, symmetry_modern, symmetry_pack = None, False, "broadcast"
    if language == "ko" and game == FIFTH_EXILE:
        rng = Random(header["seed"])
        rng.sample(header["players"], len(header["players"]))
        symmetry_seed = rng.randrange(2 ** 32)

    def event_payload(event: dict, turn: int) -> dict:
        nonlocal symmetry_modern, symmetry_pack
        payload = {key: event[key] for key in EVENT_FIELDS}
        kind = event["msg_type"]
        if id(event) in projection:
            payload["content"] = projection[id(event)]
        if symmetry_seed is not None:
            if kind in ("sym_setup", "sym_tools"):
                setup = json.loads(event["content"])
                symmetry_modern = setup["version"] >= 3
                if kind == "sym_setup":
                    symmetry_pack = setup.get("puzzle_pack", "broadcast")
            if kind == "sym_tutorial" or (
                    symmetry_modern and kind in ("sym_puzzles", "sym_tools", "sym_board", "sym_reveal")):
                payload["content"] = _localize_symmetry_images(event["content"], kind, symmetry_seed, symmetry_pack)
        if full_match and type(event.get("turn")) is int:
            turn = event["turn"]
        if turn in translations and id(event) not in projection:
            payload["translation"] = translations[turn]
        return payload

    if full_match:
        steps = [
            {"events": [event_payload(row, index)]}
            for index, row in enumerate(row for row in rows[1:] if row["type"] == "event")
        ]
        last = rows[-1]
        complete = last["type"] == "result"
        interrupted = last["type"] == "interrupted"
        if complete or interrupted:
            steps.append({"events": [{
                "msg_type": "match_result" if complete else "match_interrupted", "agent_name": "System",
                "content": json.dumps(last, ensure_ascii=False) if complete else "중단되기 전까지의 기록입니다.",
                "visible_to": "all",
            }]})
        return {
            "format": "match", "game": game, "players": header["players"],
            "model": header.get("model"), "effort": header.get("effort"), "provider": header.get("provider"),
            "seed": header["seed"],
            "model_players": header.get("model_players"),
            "model_overrides": header.get("model_overrides"),
            "image_model": header.get("image_model"),
            "image_model_overrides": header.get("image_model_overrides"),
            "image_effort_overrides": header.get("image_effort_overrides"),
            **({"final_scores": header["final_scores"]} if "final_scores" in header else {}),
            "board": PARK_ROWS if game.endswith(" · 양자택일") else None,
            "complete": complete, "interrupted": interrupted, "model_calls": last.get("model_calls"), "steps": steps,
            **translated,
        }
    steps = []
    turn = 0
    for row in rows[1:]:
        if row["type"] != "step":
            continue
        events = []
        for event in row["events"]:
            if event["msg_type"] in EVENT_TYPES:
                events.append(event_payload(event, turn))
            turn += 1
        steps.append({"phase": row["phase"], "round": row["round"], "player": row["player"], "events": events})
    return {
        "format": "grass",
        "model": header["model"],
        "scores": header["initial_scores"],
        "priority": header["priority"],
        "rounds": header["discussion_rounds"],
        "board": PARK_ROWS,
        "complete": rows[-1]["type"] == "result",
        "steps": steps,
        **translated,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="데블스 플랜 플레이 관전과 다시 보기")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    asset_lock = Lock()
    built_sources = None

    def rebuild_ui() -> None:
        nonlocal built_sources
        sources = {}
        for directory, subdirectories, files in UI.walk():
            subdirectories[:] = [name for name in subdirectories if name not in {"dist", "node_modules"}
                                 and not name.startswith(".")]
            for name in files:
                if not name.startswith("."):
                    path = directory / name
                    sources[path] = path.stat().st_mtime_ns
        if sources == built_sources and all((UI / asset).is_file() for asset, _ in ASSETS.values()):
            return
        npm_bin = "npm.cmd" if sys.platform == "win32" else "npm"
        subprocess.run([npm_bin, "run", "build"], cwd=UI, check=True, timeout=30, stdout=subprocess.DEVNULL)
        built_sources = sources

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            url = urlsplit(self.path)
            try:
                if url.path == "/roster":
                    if not ROSTER_HTML.is_file():
                        self.send_error(404, "web/roster.html not found")
                        return
                    self.respond(
                        ROSTER_HTML.read_bytes(),
                        "text/html; charset=utf-8",
                        csp="default-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
                    )
                elif url.path == "/roster-names.js":
                    run_id = parse_qs(url.query).get("run", [""])[0]
                    self.respond(build_roster_names_js(run_id), "text/javascript; charset=utf-8")
                elif url.path == "/api/roster":
                    if not ROSTER_JSON.is_file():
                        self.send_error(404, "games/roster.json not found")
                        return
                    self.respond_json(json.loads(ROSTER_JSON.read_text(encoding="utf-8")))
                elif url.path in ASSETS:
                    name, mime = ASSETS[url.path]
                    with asset_lock:
                        if url.path == "/":
                            try:
                                rebuild_ui()
                            except (OSError, subprocess.SubprocessError) as error:
                                print(f"웹 빌드 실패: {error}", file=sys.stderr)
                                self.send_error(500, "Could not build the web interface",
                                                "Check the server terminal, fix the build error, and refresh.")
                                return
                        body = (UI / name).read_bytes()
                    if url.path == "/":
                        run_id = parse_qs(url.query).get("run", [""])[0]
                        src_attr = f"/roster-names.js?run={quote(run_id, safe='')}" if run_id else "/roster-names.js"
                        tag = f'<script src="{src_attr}" defer></script></body>'.encode("utf-8")
                        body = body.replace(b"</body>", tag) if b"</body>" in body else body + tag
                    self.respond(body, mime)
                elif url.path == "/api/runs":
                    self.respond_json(list(find_matches(PLAY_RESULTS)))
                elif url.path == "/api/catalog":
                    self.respond_json(match_catalog(PLAY_RESULTS))
                elif url.path == "/api/cases":
                    self.respond_json(case_catalog(PLAY_RESULTS))
                elif url.path == "/api/summary":
                    query = parse_qs(url.query)
                    name = query.get("run", [""])[0]
                    refresh = query.get("refresh", ["0"])[0] == "1"
                    self.respond_json(get_match_summary(name, refresh=refresh))
                elif url.path == "/api/match":
                    query = parse_qs(url.query)
                    name = query.get("run", [""])[0]
                    logs = find_matches(PLAY_RESULTS)
                    log = logs.get(name)
                    if log is None:
                        self.send_error(404)
                        return
                    match = read_match(log, language=query.get("lang", ["ko"])[0])
                    if match.get("format") == "match" and match["complete"]:
                        match["next_match"] = next_match(PLAY_RESULTS, logs, name)
                    self.respond_json(match)
                else:
                    self.send_error(404)
            except FileNotFoundError:
                self.send_error(404)
            except (json.JSONDecodeError, KeyError, TypeError):
                self.send_error(422, "Could not read the match log")

        def do_POST(self) -> None:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            url = urlsplit(self.path)
            if url.path == "/api/match-title":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    run_id = str(payload.get("run") or "").strip()
                    title = str(payload.get("title") or "").strip()
                    log = find_matches(PLAY_RESULTS).get(run_id)
                    if log is None:
                        self.send_error(404, "Match not found")
                        return
                    meta = log.parent / "match_meta.json"
                    if title:
                        meta.write_text(json.dumps({"title": title}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    elif meta.is_file():
                        meta.unlink()
                    self.respond_json({"status": "saved", "title": _load_match_title(run_id)})
                except (OSError, ValueError, KeyError, TypeError) as error:
                    self.send_error(400, str(error))
                return
            if url.path != "/api/roster":
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                lineup = payload.get("default_lineup")
                if not isinstance(lineup, list) or len(lineup) != 16:
                    self.send_error(400, "default_lineup must contain exactly 16 player IDs")
                    return
                data = json.loads(ROSTER_JSON.read_text(encoding="utf-8"))
                players = data.get("players", {})
                if any(pid not in players for pid in lineup) or len(set(lineup)) != 16:
                    self.send_error(400, "Invalid or duplicate player IDs")
                    return
                data["default_lineup"] = lineup
                if "match_title" in payload:
                    data["next_match_title"] = str(payload.get("match_title") or "").strip()
                ROSTER_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self.respond_json({"status": "saved", "default_lineup": lineup, "next_match_title": data.get("next_match_title", "")})
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.send_error(400, str(error))

        def respond_json(self, data: object) -> None:
            self.respond(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), "application/json")

        def respond(self, body: bytes, mime: str, *, csp: str | None = None) -> None:
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if mime == "application/json" else "no-cache")
            self.send_header(
                "Content-Security-Policy",
                csp or "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"데블스 플랜 웹        http://127.0.0.1:{server.server_port}", flush=True)
        print(f"64명 플레이어 선택 UI  http://127.0.0.1:{server.server_port}/roster", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()