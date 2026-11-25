"""Build a LOCAL fake release folder to exercise the updater against an installed tree (no network, throwaway key).
    python -I make_fake_release.py --motor <installed resources/motor> --out <new folder> [--bad-engine]
Creates <out>/release.json, release.json.sig, engine-0.0.2.zip (the installed engine + a VERSION.txt), pack-demo-1.zip, and
<out>/allowed_signers (PUBLIC key only; the private key lives in a temp folder that is deleted before exit).
--bad-engine makes the engine zip broken (its entry script raises) so the health check fails and the swap must roll back."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmedit_update as U  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--motor", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bad-engine", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True)
    motor = Path(a.motor)
    ez = out / "engine-0.0.2.zip"
    with zipfile.ZipFile(ez, "w", zipfile.ZIP_DEFLATED) as z:
        for f in motor.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                data = f.read_bytes()
                if a.bad_engine and f.name == "bmedit_cli.py":
                    data = b"raise SystemExit('broken engine build')\n"
                z.writestr(f.relative_to(motor).as_posix(), data)
        z.writestr("VERSION.txt", "0.0.2")
    pz = out / "pack-demo-1.zip"
    with zipfile.ZipFile(pz, "w") as z:
        z.writestr("README.txt", "demo pack: stands for models/library packs")
    comps = [
        {"name": "engine", "version": "0.0.2", "dest": "resources/motor", "file": ez.name,
         "healthcheck": ["@python", "-I", "@/resources/motor/bmedit_cli.py", "--help"]},
        {"name": "pack-demo", "version": "1", "dest": "packs/demo", "file": pz.name},
    ]
    for c in comps:
        f = out / c["file"]
        c["sha256"] = hashlib.sha256(f.read_bytes()).hexdigest()
        c["size"] = f.stat().st_size
    (out / "release.json").write_text(json.dumps({"schema": 1, "channel": "test", "components": comps}, indent=1), encoding="utf-8")
    tmp = Path(tempfile.mkdtemp(prefix="bmedit-fakekey-"))
    try:
        key = tmp / "k"
        subprocess.run([U.SSH_KEYGEN, "-q", "-t", "ed25519", "-N", "", "-C", "test-release", "-f", str(key)], check=True)
        pub = (tmp / "k.pub").read_text().split()
        (out / "allowed_signers").write_text(f'{U.PRINCIPAL} namespaces="{U.NAMESPACE}" {pub[0]} {pub[1]}\n')
        subprocess.run([U.SSH_KEYGEN, "-Y", "sign", "-q", "-f", str(key), "-n", U.NAMESPACE, str(out / "release.json")], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("fake release ready:", out)


if __name__ == "__main__":
    main()
