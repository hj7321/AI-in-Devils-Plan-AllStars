# Detailed Usage Guide (HOW TO USE)

This guide walks you through installing **AI in The Devil's Plan: All-Stars Simulator** locally (using Windows PowerShell) and running, spectating, and summarizing AI matches with your own custom players.

## Table of Contents

1. [Prerequisites & Installation](#1-prerequisites--installation)
2. [Preparing Custom Players (`games/roster.json`)](#2-preparing-custom-players-gamesrosterjson)
3. [Starting the Web Server & Selecting a Game and Players](#3-starting-the-web-server--selecting-a-game-and-players)
4. [Running a Match (Script / Codex / API)](#4-running-a-match-script--codex--api)
5. [Resuming Interrupted Matches (`--resume`) & Match Summary](#5-resuming-interrupted-matches---resume--match-summary)
6. [Troubleshooting](#6-troubleshooting)

---

## 1. Prerequisites & Installation

### Requirements
- **Python 3.12+** (`uv` recommended)
- **Node.js 20+** and `npm` (for building the web UI)
- **AI Model Account** (optional):
  - **Free Testing**: Run immediately in scripted mode without any model account or API key
  - **Codex CLI**: ChatGPT Plus / Pro subscription (`codex login`)
  - **Claude Code / OpenAI API / Anthropic API**: Respective service account or API key
  - **Match Summary Feature (optional)**: Free `GEMINI_API_KEY` ([Google AI Studio](https://www.google.com/search?q=https%3A%2F%2Faistudio.google.com%2F))

### Installation Commands (PowerShell)
```powershell
git clone https://github.com/hj7321/AI-in-Devils-Plan-AllStars.git
cd AI-in-Devils-Plan-AllStars

# Set up Python virtual environment and install dependencies
uv sync --locked --python 3.12
.\.venv\Scripts\Activate.ps1

# Install web UI dependencies
npm --prefix web/ui ci --ignore-scripts
```

### `.env` Configuration (Optional)
Create a `.env` file at the project root and add only the keys you need.
```env
GEMINI_API_KEY=your_gemini_api_key_here
# Add these only if you call APIs directly
# OPENAI_API_KEY=...
# ANTHROPIC_API_KEY=...
```

[↑ Back to Table of Contents](#table-of-contents)

---

## 2. Preparing Custom Players (`games/roster.json`)

The public repository includes only an anonymized sample (`games/roster.example.json`).

### Option A: Copy the Sample File and Edit Manually
```powershell
Copy-Item games/roster.example.json games/roster.json
```
Open `games/roster.json` and edit each player's `display_name`, `archetype`, `speech_style`, `stats`, and `persona` as desired. See [games/roster\_schema.md](https://www.google.com/search?q=games%2Froster_schema.md) for the full schema.

### Option B: Batch Auto-Generation Using Gemini Free Tier
List your desired candidates in `raw_data/players_seed.json`, then run the script below to auto-generate `games/roster.json`.
```powershell
python scripts/build_roster.py
```

[↑ Back to Table of Contents](#table-of-contents)

---

## 3. Starting the Web Server & Selecting a Game and Players

Start the local web server in **Terminal 1**.
```powershell
python -m web.spectator
```
- **Home / Replay Viewer**: `http://127.0.0.1:8765/`
- **Game & Player Selection UI**: `http://127.0.0.1:8765/roster`

### Player Selection Steps
1. Click a game in the **Game List** (`게임 목록`) on the home screen → click **`Select Players for This Game ★` (`이 게임 플레이어 선택 ★`)** (or choose a game from the top dropdown at `/roster`).
2. Click to select players up to the game's capacity (e.g., 5 for `HIT, STAY`, 6 for `Russian Roulette`, 16 for `Either/Or`).
3. Optionally enter a title (e.g., `5-Player Showdown`) in the **`Match Name (Optional)` (`매치 이름 (선택)`)** field on the right.
4. Click **`Save N Players` (`N명 저장하기`)** in the top-right and confirm the `Saved!` (`저장 완료!`) message.
5. Copy the **PowerShell execution command** automatically generated in the bottom-right corner.

[↑ Back to Table of Contents](#table-of-contents)

---

## 4. Running a Match (Script / Codex / API)

Keep the web server (**Terminal 1**) running and open a **new PowerShell window (Terminal 2)** to run the match.

### Free Scripted Policy Test (No API/Subscription Required)
```powershell
python -m games.hit_stay --output play_results/matches/script-test-1/day6-main/events.jsonl
```

### Running with Codex CLI Subscription (Recommended Example)
First check your login status (`codex login status`).
```powershell
$env:PYTHONUTF8=1
$env:DEVILS_PLAN_CODEX_TIMEOUT_SECONDS=600
python -m games.hit_stay --provider codex --model gpt-6-luna --effort low --no-allow-review --output play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
```

### Key Runtime Options
| Option | Description |
| --- | --- |
| `--provider` | Model provider (`codex`, `openai`, `claude-code`, `anthropic`) |
| `--model` | Model ID to use (e.g., `gpt-6-luna`, `gpt-6.1-sol`) |
| `--effort` | Reasoning effort (`low`, `medium`, `high`, `xhigh`) |
| `--no-allow-review` | Disables pre-submission review calls to save time and usage |
| `--seed <number>` | Fixes the random seed for card decks/dice (for controlled comparisons) |
| `--output <path>` | Setting `play_results/matches/<folder>/<stage>/events.jsonl` enables live web spectating |

Once the match starts, refresh your browser (`F5`) at `http://127.0.0.1:8765/` to open the live match from its game card.

[↑ Back to Table of Contents](#table-of-contents)

---

## 5. Resuming Interrupted Matches (`--resume`) & Match Summary

### Resuming After a Rate Limit or Interruption
Every turn is automatically saved to `events.jsonl` and `events.decisions.jsonl`. If a run stops mid-match, simply re-run the same command with **`--resume`** to continue from where it left off.
```powershell
$env:PYTHONUTF8=1
$env:DEVILS_PLAN_CODEX_TIMEOUT_SECONDS=600
python -m games.hit_stay --resume --output play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
```
> **Note**: Until you finish resuming the match, avoid saving a different player lineup in `/roster`.

### Match Summary & Title Editing
- **View in Web UI**: Click **`✨ Match Summary` (`✨ 경기 요약`)** at the top of the replay screen (displays duration, final standings, activity breakdown, and Gemini highlight summary, cached in `summary.md`).
- **Edit Title**: Click **`✏️ Edit Title` (`✏️ 제목 수정`)** right above the game title on the replay screen to rename it inline anytime.
- **Generate Summary from Terminal**:
  ```powershell
  python scripts/summarize_match.py play_results/matches/codex-hit-stay-1/day6-main/events.jsonl
  ```

[↑ Back to Table of Contents](#table-of-contents)

---

## 6. Troubleshooting

- **`input is not valid UTF-8` error (Windows)**
  - Caused by a conflict between Windows default encoding (CP949) and Codex CLI (UTF-8). Run `$env:PYTHONUTF8=1` before executing the match.
- **`Play logs already exist` (`이미 플레이 기록이 있습니다`) error**
  - Add `--resume` to continue an existing folder, or change the folder name in `--output` (or delete the existing folder) for a fresh run.
- **Match runs with the previous lineup instead of newly selected players**
  - After selecting players in `/roster`, make sure to click **`Save N Players` (`N명 저장하기`)** and verify `Saved!` (`저장 완료!`) before running the command.
- **Codex 5-hour usage limit reached (`You've hit your usage limit`)**
  - Everything up to the last completed turn is saved automatically. Resume with `--resume` after the reset time shown in the message.

[↑ Back to Table of Contents](#table-of-contents)