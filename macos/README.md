# FLAC Verifier — macOS (Intel) port

Unofficial macOS build of [FraysKosher/flac-verifier](https://github.com/FraysKosher/flac-verifier)
(AGPL-3.0-or-later). Targets **macOS 13 Ventura or newer on Intel (x86_64)**.

Nothing in the forensic engine is modified. This folder only adds packaging.

| File | Purpose |
|---|---|
| `../.github/workflows/build-macos.yml` | GitHub Actions workflow (runner `macos-15-intel`) |
| `flac_verifier_macos.spec` | PyInstaller recipe for the `.app` (the Windows spec is untouched) |
| `apply_macos_patches.py` | Four small, guarded source patches applied at build time (see its header) |
| `smoke_test.py` | Runs the built app and checks its verdicts equal the original Python source's |
| `make_icon.py`, `AppIcon.icns`, `AppIcon_1024.png` | App icon and its generator |

## Source patches (all macOS-only or macOS-guarded)
1. `main.py` – the frozen app makes sure the engine subprocess has a stdout pipe.
2. `gui_v3.py` – in-app updater disabled on macOS (it downloads a Windows `.exe`).
3. `motor_flac.py`, `library_db.py` – ignore Finder `._name.flac` AppleDouble stubs
   (detected by name **and** magic bytes) so they are not reported as corrupt tracks.

## Why SciPy is pinned to 1.15.3
The packaged app bundles only SciPy's `pypocketfft` module (as the Windows build does),
and SciPy 1.16+ removed it.

## First launch (unsigned app)
Open the DMG, drag **FLAC Verifier** to **Applications**, then **right-click → Open → Open**
(once). If macOS says the app is "damaged", run in Terminal:
`xattr -dr com.apple.quarantine "/Applications/FLAC Verifier.app"`
