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


if __name__ == "__main__":
    for step in (patch_main, patch_gui_v3, patch_motor_flac, patch_library_db):
        print(step())
