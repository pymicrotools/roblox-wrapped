# Roblox Wrapped

See how much Roblox you really play, and make "Wrapped"-style cards to share.

Roblox Wrapped is a free, open-source Mac app. It reads the log files Roblox already saves on your computer, adds up your play time per game, and turns it into stats and shareable pictures.

**Website:** [pymicrotools.github.io/roblox-wrapped-site](https://pymicrotools.github.io/roblox-wrapped-site/) · **Download:** [latest release](https://github.com/pymicrotools/roblox-wrapped/releases/latest)

<p align="center">
  <img src="examples/story-scoreboard.png" width="230" alt="Story card, Scoreboard theme">
  <img src="examples/square-paper.png" width="320" alt="Square card, Paper theme">
</p>

*The cards above use made-up example data.*

<p align="center"><img src="docs/dashboard.png" width="760" alt="The dashboard (sample data)"></p>

## What it does

- **Dashboard** with Today, This Week, This Month, This Year and All Time tabs, a play-time chart, your top games and a live "Playing" dot.
- **Comparisons and extras:** "+3h vs last week", play streaks, and a fun label like Night Owl 🦉 or Grinder 🔥.
- **Card Studio:** make a 9:16 card (for TikTok and Stories) or a 1:1 card (for Discord). Pick the period and a theme (Scoreboard, Paper, Night, Mint or Mono), choose which stats to show, then save a PNG or copy it to the clipboard.
- **Your history is kept.** Roblox deletes old logs after about a week. The app saves your sessions, so they survive.

## Privacy promise

This is the whole reason the app exists in this form:

- It **only reads log files** that Roblox already saves on your Mac.
- It **never logs in** to Roblox. No password, no cookie, no account.
- It **never touches the game.** It doesn't read or change the Roblox process, so it can't trigger anti-cheat.
- **No analytics, no tracking, no telemetry.** Many players are kids, so nothing about you leaves your computer.
- The only internet use is asking Roblox's public web pages for **game names and icons**. Nothing about you is sent. If you're offline, games show up as "Place 12345".

Your data lives in `~/Library/Application Support/RobloxWrapped/`. Settings has a button to open that folder and one to delete everything.

## Download (Mac)

1. Go to the [latest release](https://github.com/pymicrotools/roblox-wrapped/releases/latest) and download `RobloxWrapped-mac.zip`.
2. Double-click the zip, then drag **Roblox Wrapped** into your Applications folder.
3. **First time only:** macOS will say it "can't be opened because Apple cannot check it for malicious software". That's because the app isn't signed with a paid Apple Developer account yet. To open it anyway:
   - **Right-click** the app, choose **Open**, then click **Open** again, or
   - go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.

You only have to do this once.

**Check the download (optional):** the release lists a SHA-256 checksum. Compare it with the output of:

```bash
shasum -a 256 ~/Downloads/RobloxWrapped-mac.zip
```

The download is built for Apple Silicon Macs (M1 and newer). On an Intel Mac, run it from source (below).

## Run from source

You need Python 3.12 or newer **with a modern Tk (8.6.13+)**. Don't use Apple's built-in Python; its Tk is old and looks bad. Use the installer from [python.org](https://www.python.org/downloads/), or Homebrew: `brew install python@3.12 python-tk@3.12`.

```bash
git clone https://github.com/pymicrotools/roblox-wrapped.git
cd roblox-wrapped
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Or double-click `run.command`, which does the setup for you the first time.

Run the tests:

```bash
.venv/bin/python -m pytest -q
```

## Build the app yourself

```bash
.venv/bin/pip install -r requirements-dev.txt
./scripts/build_mac.sh
```

This makes `dist/Roblox Wrapped.app`, plus `RobloxWrapped-mac.zip` and its checksum.

## How it works

Roblox writes a log file for each time you play, in `~/Library/Logs/Roblox/`. The app finds the lines that say which game you joined and when you left, turns them into play sessions, and saves them in a small local database. Sessions shorter than a minute are ignored in the stats.

The log format isn't documented and can change when Roblox updates. If the app stops finding your sessions after an update, all the log patterns live in one file, `wrapped/logs/parser.py`, so that's the only place to fix. Please open an issue and paste a few log lines (remove anything personal first).

## Not affiliated with Roblox

Roblox Wrapped is an independent fan project. It is not made, endorsed or supported by Roblox Corporation. "Roblox" is a trademark of Roblox Corporation. The cards never use Roblox logos.

## Credits and license

Code is under the [MIT License](LICENSE). The bundled fonts, [Outfit](https://fonts.google.com/specimen/Outfit) and [Inter](https://fonts.google.com/specimen/Inter), are under the SIL Open Font License (see `assets/fonts/`).
