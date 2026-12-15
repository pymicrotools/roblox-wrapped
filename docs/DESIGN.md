# DESIGN.md — Roblox Wrapped UI & share cards

Read this before any UI, widget, animation, or share-card work. Project rules live in CLAUDE.md.

## 1. Design — it must feel ALIVE, not like a default CustomTkinter app

The default CustomTkinter look (grey frames, blue buttons, flat everything) is **banned**. Every screen should feel like a modern gaming app: vibrant, smooth, reactive. If a screen looks like a settings dialog, redo it.

### Visual identity
- **Dark-first** (gamers live in dark mode), light mode supported.
- Background is not flat black: deep navy/indigo (`#0B0F1A`) with cards one step lighter (`#141A2A`) and a subtle 1px border (`#222A3F`).
- **Accent gradient** used for highlights, the #1 game, and primary buttons: electric violet `#7C5CFF` → hot pink `#FF4FD8` → warm orange `#FFB547`. Pre-render gradients with Pillow into `CTkImage`s (Tk has no native gradients).
- Secondary accents: cyan `#3DDCFF` (time), lime `#7CFF6B` (streaks/positive deltas), coral `#FF6B6B` (negative deltas).
- Big rounded corners (16–24px on cards, 12px on buttons), generous padding (spacing scale: 4, 8, 12, 16, 24, 32, 48).
- Typography with **strong hierarchy**: huge numbers (48–64pt bold) for headline stats, small muted labels (11–12pt, 60% opacity color) above them.
- Game icons everywhere — a game list without icons looks dead. Round their corners with a Pillow mask.
- Never override with `fg_color="transparent"` everywhere and call it done; every widget gets an intentional color from `theme.py`.

### Motion — the "life" (implement in `ui/animate.py`)
Build one small tween engine and use it everywhere:
```python
# ui/animate.py — sketch
def ease_out_cubic(t): return 1 - (1 - t) ** 3
def ease_out_back(t, s=1.70158): return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2

def tween(widget, duration_ms, on_update, easing=ease_out_cubic, on_done=None):
    """Calls on_update(progress 0..1) ~60fps via widget.after(16). Cancels safely if widget is destroyed."""
```
Required animations:
- **Count-up numbers:** stats animate from 0 to their value (~800ms, ease-out) when a tab opens. "47h 12m" ticking up is the single biggest "alive" effect.
- **Bar charts grow:** custom bars on a `CTkCanvas` grow from 0 with a slight stagger (each bar starts 40ms after the previous).
- **Staggered entrance:** cards fade/slide in one after another (offset 8–16px, 40–60ms stagger). Tk can't do true opacity on widgets — fake fades by tweening colors from background to final color.
- **Sliding tab indicator:** the active-tab pill glides to the new tab instead of jumping.
- **Hover states on everything clickable:** cards lift (border brightens to accent, background lightens a step), buttons glow, cursor becomes `"pointinghand"` (the Mac cursor name).
- **Press feedback:** buttons dim briefly on click.
- **Skeleton loaders:** while data/icons load, show shimmering placeholder blocks (animated color pulse), never a blank area or a frozen window.
- **Toasts:** slide in from the top-right for events ("✨ Weekly recap ready!", "Card saved"), auto-dismiss after 3s.
- **Celebrations:** new record or streak milestone → confetti burst drawn on a canvas overlay (~1.2s).
- **Idle life:** a subtle "Live" pulse dot next to "Tracking" while Roblox is running; current session timer ticking in real time.

Motion rules:
- 150–300ms for small UI feedback, 600–900ms for number/chart reveals. Nothing longer than 1s blocks interaction.
- Cancel running tweens when switching views (keep `after` IDs and `after_cancel` them) — leaked `after` loops cause lag and errors on destroyed widgets.
- Reuse widgets and update them; don't destroy/rebuild whole views on every tab switch (causes flicker on Mac).
- Settings toggle "Reduce motion" → all durations become 0.

### Screens
1. **Dashboard** — time tabs at top (sliding pill). Hero card with a gradient: total playtime (count-up) + comparison chip ("▲ 3h 20m vs last week"). Below: **Top Games** list (icon, name, hours, animated progress bar relative to #1, rank badge — #1 gets the gradient and a crown), a **daily activity bar chart**, and small stat cards (sessions, longest session, streak 🔥, most active hour).
2. **Game detail** — big blurred game icon as the header background (Pillow `GaussianBlur` + dark overlay), total time, first/last played, sessions list, servers & regions.
3. **Card Studio** — live preview of the share card, choose period, format (9:16 / 1:1), color theme (3–5 gradient presets), toggle which stats appear. Buttons: **Save PNG** and **Copy to clipboard**. Make this screen feel like the fun "reward" of the app.
4. **Settings** — log folder (auto-detected, with a "Found ✅" status), reduce motion, appearance mode, background tracking toggle, "Open data folder", "Delete all data".
5. **First launch / onboarding** — 2–3 friendly steps: what it does, the privacy promise ("We never ask for your password"), then the first scan with an animated progress indicator and a "Found 34 sessions!" reveal.

### Fun labels (personality)
Generate labels from stats and show them on the dashboard and share card, e.g. "Night Owl 🦉" (most play after 23:00), "Weekend Warrior", "Loyal Fan" (>60% time in one game), "Explorer 🧭" (10+ different games), "Grinder 🔥" (7-day streak). Keep the label logic in `stats/`, simple and testable.

### Share cards (`cards/render.py`)
- Full-bleed gradient background with soft blurred blobs for depth, rounded game icons, huge playtime number, top 3–5 games with bars, fun label, period title ("My Week on Roblox · Dec 8–14").
- Small "made with Roblox Wrapped" + GitHub link footer (this is the growth loop).
- Render at full resolution with bundled fonts; preview downscaled in the UI.
- Do **not** use Roblox's logo or trademarked branding on cards or the app icon; game icons fetched from the API for the user's own games are fine to show.

---


## 2. macOS UI notes

### Retina / HiDPI
- Always use `ctk.CTkImage(light_image=..., dark_image=..., size=(w, h))` — never raw `PhotoImage` — so images are crisp on Retina.
- Ship icons as **2x PNGs** (e.g. 48×48 file for a 24×24 display size).
- Don't hardcode pixel scaling; CustomTkinter handles macOS scaling.

### Fonts on macOS
- UI font: use the macOS system font. Check `tkinter.font.families()` for `"SF Pro Display"` / `"SF Pro Text"`; fall back to `"Helvetica Neue"`. Define all fonts in `ui/theme.py` once.
- `ctk.FontManager.load_font()` **does not work on macOS** — Tk can't load a .ttf from a path on Mac. Don't rely on custom UI fonts unless installed in `~/Library/Fonts`.
- Share cards (Pillow) **can** use bundled fonts by path — put OFL-licensed fonts in `assets/fonts/` and use them there.
- **Emoji in Tk on macOS can render inconsistently** (wrong size, misalignment). In the UI prefer small PNG icons; use emoji sparingly and test. In Pillow share cards, render emoji with Apple Color Emoji (`/System/Library/Fonts/Apple Color Emoji.ttc`, size 160, `embedded_color=True`) then scale, or use PNG icons.

### macOS UI behavior
- Respect light/dark mode: `ctk.set_appearance_mode("system")`. Every color in `theme.py` is a `(light, dark)` tuple.
- Keyboard shortcuts use **Command**, not Control: bind `<Command-w>`, `<Command-q>`, `<Command-comma>` (Settings), `<Command-1>`…`<Command-5>` for tabs.
- Trackpad scrolling: `<MouseWheel>` deltas on Mac are small integers (not ±120 like Windows) — normalize in one helper.
- Set a minimum window size (e.g. 1000×680) and test at full screen.
- Don't fight the native title bar; a custom title bar on Mac breaks traffic lights, full screen, and Spaces.