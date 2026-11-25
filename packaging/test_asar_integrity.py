"""Evidence that the packaged exe enforces asar integrity (fuses OnlyLoadAppFromAsar + EnableEmbeddedAsarIntegrityValidation).
    python -I packaging/test_asar_integrity.py <win-unpacked dir> <scratch dir (new)>
Copies the unpacked app WITHOUT python/bin/motor (not needed to start the window), makes variants of app.asar and launches each for a few seconds.
Only the process tree it started is killed (taskkill /T on its own PID)."""
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

src, scratch = Path(sys.argv[1]), Path(sys.argv[2])
if scratch.exists():
    sys.exit("scratch dir must not exist")
skip = shutil.ignore_patterns("python", "bin", "motor", "installer")


def variant(name, mutate=None):
    d = scratch / name
    shutil.copytree(src, d, ignore=skip)
    if mutate:
        f = d / "resources" / "app.asar"
        b = bytearray(f.read_bytes())
        mutate(b)
        f.write_bytes(b)
    return d


def header_len(b):
    return struct.unpack("<I", b[12:16])[0]


def flip_header(b):
    b[16 + 10] ^= 1


def flip_body(b):
    b[16 + header_len(b) + 100] ^= 1


def launch(d):
    exe = next(p for p in d.glob("*.exe"))
    pr = subprocess.Popen([str(exe), f"--user-data-dir={d / 'ud'}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(7)
    code = pr.poll()
    out = f"exited with code {code}" if code is not None else "still running after 7 s"
    subprocess.run(["taskkill", "/PID", str(pr.pid), "/T", "/F"], capture_output=True)
    return out


for name, mut in (("untouched", None), ("header-byte-flipped", flip_header), ("body-byte-flipped", flip_body)):
    d = variant(name, mut)
    print(f"{name:22s} -> {launch(d)}")
shutil.rmtree(scratch, ignore_errors=True)
