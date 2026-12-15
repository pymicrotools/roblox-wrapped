# PACKAGING.md — Building & releasing Roblox Wrapped

Read this before building the `.app`, making a GitHub release, or writing README download steps.

## macOS build & distribution
- Build: `pyinstaller --windowed --name "Roblox Wrapped" --icon assets/icon.icns --add-data "assets:assets" main.py`.
- Include CustomTkinter's assets (`--collect-data customtkinter`).
- Resolve asset paths via a helper that checks `sys._MEIPASS` so it works both from source and the bundled `.app`.
- Build on Apple Silicon → arm64 `.app`. Intel users need an Intel build (or `--target-arch universal2` if every dependency supports it).
- Unsigned apps trigger Gatekeeper ("can't be opened because Apple cannot check it"). README must explain: right-click → **Open**, or System Settings → Privacy & Security → **Open Anyway**. Proper fix later: Apple Developer ID signing + notarization.
- Zip the `.app` with `ditto -c -k --keepParent "Roblox Wrapped.app" RobloxWrapped-mac.zip` (plain `zip` can break the bundle). Upload to GitHub Releases with a SHA-256 checksum.

---


## GitHub release checklist
- Bump the version in one place (e.g. `wrapped/__init__.py` → `__version__`).
- Build the `.app`, open it on a clean account to test, then zip with `ditto`.
- Create a GitHub Release with the zip, the SHA-256 checksum, a short changelog, and a screenshot/GIF.
- README "Download" section: link to the latest release + the Gatekeeper right-click → Open steps.