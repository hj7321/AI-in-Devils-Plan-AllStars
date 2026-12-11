# 😈 AI in The Devil's Plan: All-Stars Simulator (All-Stars Fork)

> **📢 Original Creator Credit & Distribution Notice**
>
> This project is an unofficial fan derivative forked and extended from [**AI-in-Devils-Plan**](https://github.com/yhg8423/AI-in-Devils-Plan) ([Original Web Demo](https://www.google.com/search?q=https%3A%2F%2Fai-in-survival.com)) by **Hyeonggeun Yun ([@yhg8423](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fyhg8423))**.
>
> This repository expands the original simulator so users can freely configure custom player personas and run simulations in their own local environment. To protect the rights of publicity, personality rights of real individuals, and the intellectual property of broadcasters, **this public repository does not include real-name data or personal play logs, nor does it operate any separate public web deployment.**

---

## To Everyone Who Loves Survival Shows.

Have you ever watched the `HIT, STAY` match in *The Devil's Plan 3* and wondered: **"What would happen if Jang Dong-min, Hong Jin-ho, Seven High, Steve Ye, and Kim Kyung-hoon played that game together?"**
Or even if you haven't yet, aren't you curious who would bluff first and who would survive if you sat those five down at the same table right now?

**If that thought gets your heart racing, try running this program locally yourself!**

---

## Motivation

While exploring the original creator's `AI-in-Devils-Plan`, an idea struck me as a longtime fan of brain survival shows (*The Genius*, *Society Game*, *Bloody Game*, *The Devil's Plan*, etc.):

_"Instead of 16 fixed fictional AI agents, how fun would it be to transplant the traits, speaking styles, and tactics of my favorite survival players into AI agents and **run matches with my own dream lineup**?"_

To bring that idea to life, I built this project on top of the original's solid game engine by adding **a custom roster system, a per-game player selection UI, a match summary feature, and Windows compatibility**.

---

## Key Additions & Improvements Over the Original

- **Per-Game Player Selection UI (`/roster`)**: Instead of a fixed 16-player lineup, choose the game you want to play first (2–16 players), select and save players matching that game's capacity, and automatically generate a ready-to-run PowerShell command.
- **Custom Persona Engine (`games/personas.py`)**: Injects custom stats (`brain`, `politics`, `risk`, `loyalty`), `speech_style`, signature tactics, and 6 personality traits defined in `games/roster.json` directly into the AI agents.
- **Permanent Per-Match Names & Inline Title Editing**: Saves `roster_names.json` and `match_meta.json` inside each match folder so past replays keep their original participant names and custom titles even if you change your lineup later.
- **✨ Match Summary Modal (`scripts/summarize_match.py`)**: Click a single button at the top of the replay viewer to open a popup with match duration, an activity breakdown table, and a highlight summary powered by the free Gemini Flash-Lite model.
- **UI, Performance & Windows Improvements**: Added game-type filters on the home screen (Main / Prison / Exile / Final), faster replay list loading via `mtime` caching, and full Windows compatibility (handling missing `fcntl`, `npm.cmd`, and UTF-8 encoding).

---

## Quick Start

For detailed installation steps, how to write a custom `roster.json`, Codex / Claude Code / API execution options, and troubleshooting, please see the [Detailed Usage Guide (HOW\_TO\_USE.en.md)](https://www.google.com/search?q=HOW_TO_USE.en.md).

```powershell
# 1. Clone the repository and install dependencies (requires Python 3.12 + Node.js)
git clone https://github.com/hj7321/AI-in-Devils-Plan-AllStars.git
cd AI-in-Devils-Plan-AllStars
uv sync --locked --python 3.12
npm --prefix web/ui ci --ignore-scripts

# 2. Copy the sample roster (then freely edit games/roster.json with your desired players/traits)
Copy-Item games/roster.example.json games/roster.json

# 3. Start the local web server (replay viewer + player selection UI)
python -m web.spectator
```

1. Open `http://127.0.0.1:8765/roster` in your browser, select **the game and participants** you want to play, and save.
2. Copy the **PowerShell command** automatically generated in the bottom-right corner and run it in a new terminal.
3. Watch the match live at `http://127.0.0.1:8765/`, and once it finishes, click the **`✨ Match Summary` (`✨ 경기 요약`)** button at the top to view the highlights.

---

## Project Documentation

- **[Detailed Usage Guide (HOW\_TO\_USE.en.md)](https://www.google.com/search?q=HOW_TO_USE.en.md)**: Installation, creating a custom roster, running with Codex/API, resuming with `--resume`, troubleshooting
- **[Roster Schema (games/roster\_schema.md)](https://www.google.com/search?q=games%2Froster_schema.md)**: Data structure and stat guidelines for `games/roster.json`

---

## License & Rights Notice

- The source code follows the **MIT License** ([LICENSE](https://www.google.com/search?q=LICENSE)), same as the original repository.
- Assets explicitly excluded from MIT coverage in the original project—such as the broadcast program's title and trademarks, show-inspired set and Piece designs—as well as any intellectual property and personality rights related to the broadcasts and cast members belong to their respective rights holders.
- This project is created strictly for non-commercial learning and personal simulation purposes, with no advertisements, sponsorships, or paid features.