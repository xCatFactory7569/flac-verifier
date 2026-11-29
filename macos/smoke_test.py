#!/usr/bin/env python3
"""Smoke test for the built macOS app (runs in CI after the build).

1. `--version` works.
2. The app's engine (`--motor-cli`) analyses a synthetic album over a real pipe,
   with parallel workers, and emits a well-formed NDJSON stream.
3. FIDELITY: the verdicts equal those produced by the original Python source
   (motor_flac.py) for the same files, so the packaging did not change results.
4. (Warning only) the GUI process starts and stays alive for a few seconds.

Usage: python3 macos/smoke_test.py "dist/FLAC Verifier.app"
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
import soundfile as sf

ROOT = os.getcwd()
APP = sys.argv[1] if len(sys.argv) > 1 else "dist/FLAC Verifier.app"
EXE = os.path.join(APP, "Contents", "MacOS", "FLAC_Verifier")
failures = []


def check(ok, label, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + label + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def pink(sr, dur, seed):
    r = np.random.default_rng(seed)
    n = int(sr * dur)
    spec = np.fft.rfft(r.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / sr)
    spec[1:] /= np.sqrt(np.maximum(f[1:], 1.0))
    x = np.fft.irfft(spec, n)
    x *= 0.6 / np.max(np.abs(x))
    return np.stack([x, np.roll(x, 97)], axis=1)


def lowpass(x, sr, fc):
    s = np.fft.rfft(x, axis=0)
    s[np.fft.rfftfreq(len(x), 1 / sr) > fc] = 0
    return np.fft.irfft(s, len(x), axis=0)


def run_engine(cmd, env):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                       timeout=600, env=env)
    events = []
    for line in p.stdout.splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return p, events


def verdicts(events):
    return {e["archivo"]: e.get("veredicto") for e in events if e.get("tipo") == "resultado"}


print(f"App under test: {APP}")
check(os.path.isfile(EXE), "executable exists inside the .app", EXE)
if failures:
    sys.exit(1)

tmp = tempfile.mkdtemp(prefix="flac_smoke_")
album = os.path.join(tmp, "album")
os.makedirs(album)
for i in range(1, 4):
    sf.write(os.path.join(album, f"{i:02d}_clean.flac"), pink(44100, 1.5, i), 44100, subtype="PCM_16")
sf.write(os.path.join(album, "04_lowpassed16k.flac"), lowpass(pink(44100, 1.5, 9), 44100, 16000),
         44100, subtype="PCM_16")
# A macOS AppleDouble stub must be ignored, not reported as a corrupt track.
with open(os.path.join(album, "._01_clean.flac"), "wb") as fh:
    fh.write(b"\x00\x05\x16\x07" + b"\x00" * 120)

env = dict(os.environ)
env["FLAC_VERIFIER_DATA_DIR"] = os.path.join(tmp, "data")
env["FLAC_VERIFIER_CACHE_DIR"] = os.path.join(tmp, "cache")

# 1 ─ version
p = subprocess.run([EXE, "--version"], capture_output=True, text=True, timeout=120, env=env)
check(p.returncode == 0 and "FLAC VERIFIER" in p.stdout, "--version", p.stdout + p.stderr)

# 2 ─ engine inside the app, real pipe, parallel workers
t0 = time.time()
p, ev = run_engine([EXE, "--motor-cli", "--path", album, "--mode", "full", "--workers", "2",
                    "--no-cache"], env)
print(f"  (engine in app finished in {time.time() - t0:.1f}s)")
check(p.returncode == 0, "app engine exit code 0", (p.stderr or "")[-600:])
check(bool(ev) and ev[0].get("tipo") == "inicio", "stream starts with 'inicio'")
check(bool(ev) and ev[-1].get("tipo") == "fin", "stream ends with 'fin'")
app_v = verdicts(ev)
check(len(app_v) == 4, "exactly 4 tracks analysed (AppleDouble stub ignored)", str(sorted(app_v)))

# 3 ─ fidelity against the original Python source
senv = dict(env)
senv["FLAC_VERIFIER_CACHE_DIR"] = os.path.join(tmp, "cache_src")
p2, ev2 = run_engine([sys.executable, "-u", os.path.join(ROOT, "motor_flac.py"), "--path", album,
                      "--mode", "full", "--workers", "1", "--no-cache"], senv)
src_v = verdicts(ev2)
check(p2.returncode == 0 and len(src_v) >= 4, "source engine ran for comparison", (p2.stderr or "")[-400:])
same = {k: v for k, v in app_v.items() if src_v.get(k) == v}
check(app_v == {k: v for k, v in src_v.items() if k in app_v} and len(same) == len(app_v) > 0,
      "verdicts identical to the Python source", f"app={app_v} source={src_v}")
for name in sorted(app_v):
    print(f"        {name:24s} -> {app_v[name]}")

# 4 ─ GUI starts (warning only: CI sessions can be flaky with windows)
gui_env = dict(env)
proc = subprocess.Popen([EXE, "--gui"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=gui_env)
time.sleep(12)
alive = proc.poll() is None
if alive:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    print("  PASS  GUI process stayed alive for 12 s")
else:
    err = (proc.stderr.read() or b"").decode("utf-8", "replace")[-1500:]
    print(f"  WARN  GUI process exited early (code {proc.returncode}). stderr tail:\n{err}")
    print("::warning::GUI launch check failed on the CI runner (could be the headless session). "
          "Open the app on your Mac to confirm.")

shutil.rmtree(tmp, ignore_errors=True)
if failures:
    print("\nSMOKE TEST FAILED:", "; ".join(failures))
    sys.exit(1)
print("\nSMOKE TEST PASSED")
