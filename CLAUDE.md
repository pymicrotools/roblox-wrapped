# CLAUDE.md — Roblox Wrapped (Python · CustomTkinter · macOS first)

This file tells Claude how to work on this project.

**Extra docs — read them when relevant:**
- `docs/DESIGN.md` → read before ANY UI, widget, animation, or share-card work.
- `docs/PACKAGING.md` → read before building the `.app`, releases, or README download steps.

---

## 1. What we're building

**Roblox Wrapped** is a free, open-source desktop app (published on GitHub) that tracks a player's Roblox playtime by reading Roblox's local log files. It shows stats per game and generates shareable "Wrapped"-style image cards.

**Core promise to users:** it never logs into Roblox, never asks for a password or cookie, never touches the Roblox process. It only *reads* log files already on the computer. Keep it that way — this is the main reason people will trust and download it.

### Features (in build order)
1. **Log reader** — parse Roblox logs into play sessions (game, start, end, server IP).
2. **Session database** — save sessions to SQLite so history survives after Roblox deletes old logs.
3. **Game info** — turn place IDs into game names and icons via Roblox's public web APIs (cached).
4. **Dashboard with time tabs** — Today · This Week · This Month · This Year · All Time.
5. **Share cards** — PNG images in 9:16 (TikTok/Stories, 1080×1920) and 1:1 (Discord, 1080×1080).
6. **Extras** — comparisons ("+3h vs last week"), streaks, records, fun labels ("Night Owl 🦉"), recap reminders.

### Time tab rules
- Use **calendar periods**, not rolling windows: "This Week" = Monday 00:00 → now (local time). "This Month" = 1st of month → now.
- Sessions crossing a boundary (e.g. played 23:30–00:45) are **split** across periods by time.
- Tabs with too little history show a friendly locked state: "📊 12 days tracked — Monthly Wrapped unlocks in 18 days", never an empty screen.

### Hard rules (never break)
- ❌ No reading/injecting/modifying the Roblox process or memory (Hyperion anti-cheat can ban users).
- ❌ No passwords, no `.ROBLOSECURITY` cookie, no account login of any kind.
- ❌ No FPS unlockers, FastFlag editors, auto-clickers, or any automation of the game.
- ✅ Only: read log files, call public unauthenticated Roblox web APIs, store data locally.
- Collect nothing about the user beyond what's needed. No analytics, no telemetry. Many users are kids.

---

## 2. Tech stack

| Purpose | Library |
|---|---|
| UI | `customtkinter` (latest) on Tk 8.6.13+ |
| Images / share cards | `Pillow` |
| HTTP | `httpx` (or `requests`) with timeouts |
| App data paths | `platformdirs` |
| Database | `sqlite3` (stdlib) |
| Packaging | `PyInstaller` → `.app` |
| Tests | `pytest` |

Python **3.12+**. Keep dependencies minimal.

### Project layout
```
roblox-wrapped/
├── CLAUDE.md
├── README.md
├── requirements.txt
├── main.py                  # entry point: builds the app, nothing else
├── wrapped/
│   ├── logs/
│   │   ├── locate.py        # finds the log folder per OS
│   │   └── parser.py        # ALL regexes live here, nowhere else
│   ├── data/
│   │   ├── db.py            # SQLite schema + queries
│   │   ├── importer.py      # scan logs → sessions → db (dedupe)
│   │   └── roblox_api.py    # place → universe → name/icon, with cache
│   ├── stats/
│   │   └── periods.py       # Today/Week/Month/Year/All math, splitting, comparisons
│   ├── cards/
│   │   └── render.py        # Pillow share-card generation
│   └── ui/
│       ├── theme.py         # colors, fonts, spacing, radii — single source of truth
│       ├── animate.py       # easing + tween engine (see §4)
│       ├── widgets/         # StatCard, GameRow, BarChart, Toast, Sidebar, Skeleton…
│       ├── views/           # DashboardView, GameDetailView, CardStudioView, SettingsView
│       └── app.py           # main window, navigation, view transitions
├── assets/
│   ├── fonts/               # bundled OFL fonts (e.g. Inter, Outfit) for share cards
│   └── icons/               # PNG icons at 2x for Retina
└── tests/
    └── fixtures/            # REAL anonymized log snippets for parser tests
```

---

## 3. macOS — read this before writing anything

### Python & Tk setup
- **Do not use Apple's system Python** (`/usr/bin/python3`) — it ships an old Tk that renders badly and has bugs.
- Use the **python.org installer** (bundles a modern Tk) **or** Homebrew: `brew install python@3.12 python-tk@3.12` (the `python-tk` formula is required; without it `import tkinter` fails).
- Verify Tk version: `python3 -c "import tkinter; print(tkinter.TkVersion, tkinter.Tcl().eval('info patchlevel'))"` → want **8.6.13 or newer**.
- Always use a venv: `python3 -m venv .venv && source .venv/bin/activate`.

### Roblox log locations
- **macOS:** `~/Library/Logs/Roblox/`
- **Windows:** `%LOCALAPPDATA%\Roblox\logs\`
- Put this in `logs/locate.py` and support both from day one, even though we develop on Mac.
- Roblox **deletes old logs** periodically (roughly a week). The importer must run often enough to save sessions to the DB before they vanish. Track which files/offsets were already imported so re-scans never duplicate sessions.

### Log parsing
- Log formats are **not documented** and can change with any Roblox update. Before writing regexes, open a few real files in `~/Library/Logs/Roblox/` and copy anonymized snippets into `tests/fixtures/`.
- Lines to look for (verify against real files; wording may differ): game join lines containing a **place ID** and **job ID**, network lines with the **server address**, and disconnect/leave lines.
- If a session has a start but no clean end (crash, force quit), end it at the **last timestamp in that log file**.
- Keep **all** regexes in `logs/parser.py`, each with a pytest using fixture lines. When parsing breaks after a Roblox update, that's the only file to fix.
- Unknown lines are ignored silently — never crash on log content.

### Roblox public APIs
- Place → universe: `https://apis.roblox.com/universes/v1/places/{placeId}/universe`
- Game details: `https://games.roblox.com/v1/games?universeIds={ids}`
- Game icons: `https://thumbnails.roblox.com/v1/games/icons?universeIds={ids}&size=512x512&format=Png`
- (Verify endpoints still work before relying on them.) Batch IDs, cache results in SQLite + icons on disk, use timeouts, back off on HTTP 429. The app must still work offline, falling back to "Place 12345" and a placeholder icon.

### App data location
Use `platformdirs.user_data_dir("RobloxWrapped")` → on Mac: `~/Library/Application Support/RobloxWrapped/`. DB, icon cache, and generated cards (or let the user pick a save location for cards — default `~/Pictures/Roblox Wrapped/`).

### Threading (very important on Mac)
- **Tk is not thread-safe, and on macOS violating this crashes the app.** Only the main thread touches widgets.
- Log scanning, API calls, card rendering → run in a `threading.Thread` / `ThreadPoolExecutor`, send results back through a `queue.Queue` polled with `self.after(50, ...)`.
- Never call `time.sleep()` or blocking I/O on the main thread — the UI freezes and macOS shows the spinning beach ball.

### Background tracking
- v1: the app imports new log data on launch and every 60s while open. Minimizing to the Dock keeps it tracking.
- v2 (optional): a LaunchAgent (`~/Library/LaunchAgents/com.robloxwrapped.collector.plist`) running `main.py --collect` hourly with no UI. Must be opt-in with a toggle in Settings and removable from the app.

## 4. Code conventions
- Type hints everywhere; small functions; dataclasses for `Session`, `GameInfo`, `PeriodStats`.
- All time math in `stats/periods.py` using timezone-aware `datetime` (local time for display, UTC for storage).
- All colors/fonts/sizes come from `ui/theme.py` — no hex codes inside view files.
- Every widget class in `ui/widgets/` is reusable and takes data in, doesn't query the DB itself. Views fetch data (via a background thread) and pass it to widgets.
- Errors shown to users are friendly ("Couldn't find Roblox logs — have you played Roblox on this Mac?") with a fix button, never a stack trace.
- Log app errors to a file in the data folder for debugging.

## 5. Testing
- `pytest` for parser (fixtures from real logs), period splitting (midnight, week, month, year boundaries, DST), dedupe on re-import, label logic.
- Run the app manually on macOS in **both light and dark mode** before calling a UI task done, and check: no frozen UI during scans, animations smooth, hover works, nothing clipped at minimum window size.

## 6. Workflow for Claude
- Before UI work, read `docs/DESIGN.md`. Before packaging, read `docs/PACKAGING.md`.
- Build in the feature order in §1. Get the parser + DB working with tests before polishing UI.
- After UI changes, describe what to look at when running `python main.py` so the user can check it.
- When unsure about a Roblox log line format, ask the user to paste a few (anonymized) real lines rather than guessing.
- Keep README.md updated: screenshots/GIF, privacy promise, download steps (including the Gatekeeper right-click → Open note), and how to run from source.