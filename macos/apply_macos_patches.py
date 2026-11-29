#!/usr/bin/env python3
"""Applies the small macOS-only source patches to a FLAC Verifier checkout.

Run from the repository root:   python3 macos/apply_macos_patches.py

Design rules (so the app's analysis is NOT altered):
  * Nothing here touches the forensic engine's scoring or detection logic.
  * Every patch is idempotent (safe to run twice) and fails LOUDLY if the
    upstream code it expects has changed, instead of silently doing nothing.
  * Every behaviour change is guarded so Windows/Linux behave exactly as before.

Patches
  1. main.py      - macOS frozen app: make sure the engine has a usable stdout.
  2. gui_v3.py    - macOS: skip the in-app updater (it downloads a Windows .exe).
  4. ui_v3/app.js - Quick Drop: show the dropped file immediately ("Analyzing...") and
                    ignore extra drops while an audit is already running.
  5. gui_v3.py    - macOS frozen app: warm up the engine in the background shortly after
                    the window opens, so the first Quick Drop is not a cold start.
  6. gui_v3.py    - macOS: do not forward the constant stream of `dragover` events to Python
                    (pywebview warns this is slow; the page already allows dropping itself),
                    and write a small timing log of drop events to
                    ~/Library/Logs/FLAC Verifier/dnd-debug.log for diagnosing slow drops.
  3. motor_flac.py + library_db.py
                  - ignore macOS AppleDouble stubs ("._Track.flac") that Finder
                    leaves on FAT/exFAT/SMB drives; they are not audio and would
                    be reported as corrupt FLAC files.
"""
import os
import sys

ROOT = os.getcwd()
MARK = "macOS port"


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8", newline="") as fh:
        return fh.read()


def write(name, text):
    with open(os.path.join(ROOT, name), "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        sys.exit(f"PATCH FAILED [{label}]: expected exactly 1 match, found {n}. "
                 f"Upstream code changed; the patch needs updating.")
    return text.replace(old, new)


APPLEDOUBLE_HELPER = '''def _is_appledouble_stub(path):
    """# macOS port: True for Finder '._name' AppleDouble metadata stubs.

    They carry the .flac extension but are not audio (they appear on FAT/exFAT/
    SMB volumes). Detected by name AND by the AppleDouble magic number, so a
    genuine file is never skipped.
    """
    if not os.path.basename(path).startswith("._"):
        return False
    try:
        with open(path, "rb") as fh:
            return fh.read(4) == b"\\x00\\x05\\x16\\x07"
    except OSError:
        return False


'''


def patch_main():
    t = read("main.py")
    if MARK in t:
        return "main.py: already patched"
    old = "    if target is CliTarget.ENGINE:\n        import motor_flac\n"
    new = (
        "    if target is CliTarget.ENGINE:\n"
        "        # macOS port: a frozen windowed app may start with no stdout; the GUI\n"
        "        # reads the engine's NDJSON events from that pipe, so make sure it exists.\n"
        "        if sys.platform == \"darwin\" and getattr(sys, \"frozen\", False):\n"
        "            for _name, _fd, _mode in ((\"stdout\", 1, \"w\"), (\"stderr\", 2, \"w\")):\n"
        "                if getattr(sys, _name) is None:\n"
        "                    try:\n"
        "                        setattr(sys, _name, open(_fd, _mode, encoding=\"utf-8\",\n"
        "                                                 buffering=1, closefd=False))\n"
        "                    except OSError:\n"
        "                        pass\n"
        "        import motor_flac\n"
    )
    write("main.py", replace_once(t, old, new, "main.py engine stdout"))
    return "main.py: patched"


def patch_gui_v3():
    t = read("gui_v3.py")
    if MARK in t:
        return "gui_v3.py: already patched"
    old = "    def check_updates(self, force: bool = False) -> dict[str, Any]:\n"
    new = (
        old
        + "        if sys.platform == \"darwin\":  # macOS port: upstream releases are Windows installers\n"
        + "            return {\n"
        + "                \"ok\": False,\n"
        + "                \"available\": False,\n"
        + "                \"error\": \"Automatic updates are not available in this macOS build. \"\n"
        + "                         \"Download newer builds from the repository's Actions/Releases page.\",\n"
        + "            }\n"
    )
    write("gui_v3.py", replace_once(t, old, new, "gui_v3 check_updates"))
    return "gui_v3.py: patched"


def patch_motor_flac():
    t = read("motor_flac.py")
    if "_is_appledouble_stub" in t:
        return "motor_flac.py: already patched"
    t = replace_once(
        t,
        '            for f in sorted(entries, key=natural_sort_key)\n'
        '            if f.lower().endswith(".flac")\n'
        '        ]',
        '            for f in sorted(entries, key=natural_sort_key)\n'
        '            if f.lower().endswith(".flac")\n'
        '            and not _is_appledouble_stub(os.path.join(path, f))\n'
        '        ]',
        "motor_flac listing")
    t = replace_once(t, 'def main_cli(argv: "list[str] | None" = None) -> int:',
                     APPLEDOUBLE_HELPER + 'def main_cli(argv: "list[str] | None" = None) -> int:',
                     "motor_flac helper")
    write("motor_flac.py", t)
    return "motor_flac.py: patched"


def patch_library_db():
    t = read("library_db.py")
    if "_is_appledouble_stub" in t:
        return "library_db.py: already patched"
    t = replace_once(
        t,
        '            (name for name in filenames if name.lower().endswith(".flac")),',
        '            (name for name in filenames\n'
        '             if name.lower().endswith(".flac")\n'
        '             and not _is_appledouble_stub(os.path.join(current_root, name))),',
        "library_db walk")
    t = replace_once(t, "def discover_albums(root_path: str) -> list[dict[str, Any]]:",
                     APPLEDOUBLE_HELPER + "def discover_albums(root_path: str) -> list[dict[str, Any]]:",
                     "library_db helper")
    write("library_db.py", t)
    return "library_db.py: patched"


def patch_ui_quickdrop():
    t = read("ui_v3/app.js")
    if MARK in t:
        return "ui_v3/app.js: already patched"
    # (a) ignore drops while an audit is running
    old = "async function launchQuickDrop(targetPath) {\n  if (!api()) return;\n"
    new = (old +
           "  if (state.dropRunning) {  // macOS port: avoid piling up duplicate drops\n"
           "    showToast(\"Already auditing a file - wait for it to finish, or press Cancel\");\n"
           "    return;\n"
           "  }\n")
    t = replace_once(t, old, new, "app.js launchQuickDrop guard")
    # (b) instant placeholder row while nothing has been reported yet
    old = "      ${state.dropResults.map((t, idx) => `"
    new = (
        "      ${state.dropRunning && !hasResults ? `\n"
        "        <div class=\"recent-row\" style=\"cursor:default\"><!-- macOS port: instant feedback -->\n"
        "          <span style=\"flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500\">"
        "${esc(state.dropTarget ? state.dropTarget.split(/[\\\\/]/).pop() : \"\")}</span>\n"
        "          <span class=\"finding-tag\">Analyzing…</span>\n"
        "        </div>` : \"\"}\n"
        + old)
    t = replace_once(t, old, new, "app.js placeholder row")
    write("ui_v3/app.js", t)
    return "ui_v3/app.js: patched"


def patch_engine_warmup():
    t = read("gui_v3.py")
    if "flac-engine-warmup" in t:
        return "gui_v3.py (warm-up): already patched"
    old = ("        _bind_native_dnd(window, api)\n"
           "        if not settings.get(\"offline_mode\", False):\n")
    new = (
        "        _bind_native_dnd(window, api)\n"
        "        if sys.platform == \"darwin\" and getattr(sys, \"frozen\", False):\n"
        "            # macOS port: run the engine once on a non-existent path (it imports everything and\n"
        "            # exits at once) so the OS caches it and the first Quick Drop starts fast.\n"
        "            def _warm_engine() -> None:\n"
        "                try:\n"
        "                    time.sleep(2.5)\n"
        "                    subprocess.run(\n"
        "                        [sys.executable, \"--motor-cli\", \"--path\",\n"
        "                         os.path.join(tempfile.gettempdir(), \"flac_verifier_warmup_nonexistent\")],\n"
        "                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,\n"
        "                        stderr=subprocess.DEVNULL, timeout=180,\n"
        "                    )\n"
        "                except Exception:\n"
        "                    pass\n"
        "            threading.Thread(target=_warm_engine, name=\"flac-engine-warmup\", daemon=True).start()\n"
        "        if not settings.get(\"offline_mode\", False):\n")
    write("gui_v3.py", replace_once(t, old, new, "gui_v3 warm-up"))
    return "gui_v3.py (warm-up): patched"


DND_LOG_HELPER = (
    "def _dnd_log(msg: str) -> None:\n"
    "    \"\"\"macOS port: tiny timing log for drag & drop diagnostics.\"\"\"\n"
    "    if sys.platform != \"darwin\":\n"
    "        return\n"
    "    try:\n"
    "        d = os.path.expanduser(\"~/Library/Logs/FLAC Verifier\")\n"
    "        os.makedirs(d, exist_ok=True)\n"
    "        stamp = time.strftime(\"%H:%M:%S\") + (\".%03d\" % int((time.time() % 1) * 1000))\n"
    "        with open(os.path.join(d, \"dnd-debug.log\"), \"a\", encoding=\"utf-8\") as fh:\n"
    "            fh.write(f\"{stamp} {msg}\\n\")\n"
    "    except Exception:\n"
    "        pass\n"
    "\n\n"
)


def patch_dnd():
    t = read("gui_v3.py")
    if "_dnd_log" in t:
        return "gui_v3.py (drag&drop): already patched"
    t = replace_once(t, "def _extract_dropped_paths(event: dict[str, Any]) -> list[str]:",
                     DND_LOG_HELPER + "def _extract_dropped_paths(event: dict[str, Any]) -> list[str]:",
                     "dnd helper")
    old = (
        "    def _on_drop(ev: dict[str, Any]) -> None:\n"
        "        paths = _extract_dropped_paths(ev)\n"
        "        if not paths:\n"
        "            return\n"
        "        try:\n"
        "            payload = json.dumps(paths, ensure_ascii=False)\n"
        "            window.evaluate_js(\n"
        "                f\"window.__flacOnNativeDrop && window.__flacOnNativeDrop({payload});\"\n"
        "            )\n"
        "        except Exception:\n"
        "            pass\n")
    new = (
        "    def _on_drop(ev: dict[str, Any]) -> None:\n"
        "        _dnd_log(\"python: drop event received\")\n"
        "        paths = _extract_dropped_paths(ev)\n"
        "        _dnd_log(f\"python: {len(paths)} path(s) resolved\")\n"
        "        if not paths:\n"
        "            return\n"
        "        try:\n"
        "            payload = json.dumps(paths, ensure_ascii=False)\n"
        "            _dnd_log(\"python: calling evaluate_js\")\n"
        "            window.evaluate_js(\n"
        "                f\"window.__flacOnNativeDrop && window.__flacOnNativeDrop({payload});\"\n"
        "            )\n"
        "            _dnd_log(\"python: evaluate_js returned\")\n"
        "        except Exception as exc:\n"
        "            _dnd_log(f\"python: evaluate_js failed: {exc!r}\")\n")
    t = replace_once(t, old, new, "dnd _on_drop")
    old = ("            doc.events.dragover += DOMEventHandler(_on_dragover, prevent_default=True, stop_propagation=False)\n")
    new = ("            if sys.platform != \"darwin\":  # macOS port: skip the dragover flood (page handles it)\n"
           "                doc.events.dragover += DOMEventHandler(_on_dragover, prevent_default=True, stop_propagation=False)\n"
           "            _dnd_log(\"python: drag & drop handlers bound\")\n")
    t = replace_once(t, old, new, "dnd dragover")
    write("gui_v3.py", t)
    return "gui_v3.py (drag&drop): patched"


if __name__ == "__main__":
    for step in (patch_main, patch_gui_v3, patch_motor_flac, patch_library_db,
                 patch_ui_quickdrop, patch_engine_warmup, patch_dnd):
        print(step())
