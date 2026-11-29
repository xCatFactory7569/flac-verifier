# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: FLAC Verifier for macOS (Intel x86_64, macOS 13+).

Separate from the upstream Windows spec (flac_verifier.spec), which is untouched.
Run from the repository root:

    pyinstaller macos/flac_verifier_macos.spec --noconfirm --clean

Differences from the Windows build:
  * ONE executable inside the .app (no separate flac_motor.exe). The GUI starts the
    engine by re-running itself with `--motor-cli`, which the code already supports.
  * pywebview uses the system WKWebView (Safari engine) through PyObjC, not WebView2.
  * Only SciPy's compiled `pypocketfft` is bundled (same trick as the Windows build),
    so SciPy must be 1.15.x (SciPy 1.16+ removed that module). The build fails loudly
    if it cannot be found.
"""
import glob
import importlib.util
import os
import re

from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))          # noqa: F821 (SPECPATH is injected)
APP_NAME = "FLAC Verifier"
BUNDLE_ID = "io.github.flacverifier.macos"

with open(os.path.join(ROOT, "main.py"), encoding="utf-8") as _fh:
    VERSION = re.search(r'^VERSION\s*=\s*"([^"]+)"', _fh.read(), re.M).group(1)

datas, binaries, hiddenimports = [], [], []

# Packages PyInstaller cannot see completely on its own. The PyObjC frameworks are
# listed because they reference each other by NAME at runtime (lazy modules).
for pkg in ("webview", "objc", "Foundation", "AppKit", "WebKit", "Quartz", "Security",
            "CoreFoundation", "PyObjCTools", "soundfile", "reportlab", "PIL"):
    try:
        d, b, h = collect_all(pkg, include_py_files=False)
    except Exception as exc:                                     # not installed / not needed
        print(f"[spec] skipping {pkg}: {exc}")
        continue
    datas += d
    binaries += b
    hiddenimports += h

binaries += collect_dynamic_libs("soundfile")
binaries += collect_dynamic_libs("_soundfile_data")               # bundled libsndfile .dylib

# SciPy's FFT extension only (the app excludes the rest of SciPy to stay small).
_spec = importlib.util.find_spec("scipy")
_found = []
if _spec and _spec.submodule_search_locations:
    _dir = os.path.join(_spec.submodule_search_locations[0], "fft", "_pocketfft")
    for _ext in glob.glob(os.path.join(_dir, "pypocketfft*.so")):
        binaries.append((_ext, "scipy/fft/_pocketfft"))
        _found.append(_ext)
if not _found:
    raise SystemExit("BUILD STOPPED: scipy's pypocketfft extension was not found. "
                     "Install scipy==1.15.3 (SciPy 1.16+ no longer ships it).")
print(f"[spec] pypocketfft bundled from: {_found[0]}")

hiddenimports += ["numpy.fft", "numpy.fft.helper", "importlib.resources"]
hiddenimports += collect_submodules("importlib.resources")
hiddenimports += [
    "motor_flac", "_motor_bits", "_motor_espectral", "_motor_veredicto", "_motor_cache",
    "informe_pdf", "verificar_flac", "gui_v3", "library_db", "covers", "scan_manager",
    "spectrogram_bridge", "updater", "theme", "bottle", "proxy_tools", "typing_extensions",
    "sqlite3", "ssl", "argparse", "multiprocessing", "multiprocessing.spawn",
    "multiprocessing.pool", "concurrent.futures", "concurrent.futures.process",
    "hashlib", "mutagen.flac", "soundfile",
    "webview.platforms.cocoa",
]

def _p(*parts):
    return os.path.join(ROOT, *parts)

datas += [
    (_p("LICENSE"), "."),
    (_p("Logo", "logo_flac_verifier.png"), "Logo"),
    (_p("Logo", "logo_flac_verifier_transparente.png"), "Logo"),
    (_p("Logo", "logo_flac_verifier_128.png"), "Logo"),
    (_p("Logo", "logo_flac_verifier.svg"), "Logo"),
    (_p("Logo", "icons"), "Logo/icons"),
    (_p("ui_v3"), "ui_v3"),
]

a = Analysis(                                                    # noqa: F821
    [_p("main.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest", "setuptools", "pip", "wheel", "IPython", "jupyter", "notebook",
        "nbformat", "matplotlib", "numpy.tests", "scipy.tests",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
        "customtkinter", "tkinterdnd2", "tkinter", "_tkinter", "gui",
        "pandas", "pyarrow", "cryptography", "lxml", "openpyxl", "xlrd",
        "sqlalchemy", "ipykernel", "sphinx", "PIL._avif", "reportlab.graphics",
        "unittest", "pydoc", "doctest", "turtle", "turtledemo",
        "scipy", "scipy.fft", "scipy.special", "scipy.linalg", "scipy.sparse",
        "scipy.signal", "scipy.optimize", "scipy.spatial", "scipy.interpolate",
        "scipy.stats", "scipy.io", "scipy.integrate", "scipy.ndimage",
        "scipy.cluster", "scipy.odr", "scipy.datasets", "scipy.fftpack",
    ],
    noarchive=False,
    optimize=0,
)

def _keep(entry):
    dest = str(entry[0]).replace("\\", "/").lower()
    if any(seg in dest for seg in ("_tcl_data/", "_tk_data/", "customtkinter/", "tkinterdnd2/")):
        return False
    src = str(entry[1]).replace("\\", "/").lower()
    if ("scipy.libs" in dest or "scipy.libs" in src) and "numpy.libs" not in src:
        return False
    return True

a.datas = [e for e in a.datas if _keep(e)]
a.binaries = [e for e in a.binaries if _keep(e)]

pyz = PYZ(a.pure)                                                # noqa: F821

exe = EXE(                                                       # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FLAC_Verifier",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                 # GUI app (no Terminal window)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,              # native: x86_64 on the Intel runner
    codesign_identity=None,        # ad-hoc signing is done as a separate workflow step
    entitlements_file=None,
)

coll = COLLECT(                                                  # noqa: F821
    exe, a.binaries, a.datas,
    strip=False, upx=False, upx_exclude=[],
    name="FLAC_Verifier",
)

app = BUNDLE(                                                    # noqa: F821
    coll,
    name=f"{APP_NAME}.app",
    icon=os.path.join(SPECPATH, "AppIcon.icns"),                 # noqa: F821
    bundle_identifier=BUNDLE_ID,
    version=VERSION,
    info_plist={
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.music",
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "AGPL-3.0-or-later. macOS port of FLAC VERIFIER.",
        # The UI is served from a local loopback web server; make that explicitly allowed.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSRemovableVolumesUsageDescription":
            "FLAC Verifier reads the FLAC files you choose on external drives.",
    },
)
