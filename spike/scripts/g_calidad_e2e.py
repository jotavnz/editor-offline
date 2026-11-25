"""Spike G: end-to-end run of motor/bmedit/enhance_ai.py on 10 s clips (720p made from spike/media) -> spike/out/calidad/."""
import json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "motor"))
os.environ.setdefault("BMEDIT_FFMPEG", os.environ["LOCALAPPDATA"] + "/bmedit/bin/ffmpeg.exe")
from bmedit import enhance_ai as E, proc  # noqa: E402

OUT = HERE / "out" / "calidad"
OUT.mkdir(parents=True, exist_ok=True)
res = {}
for name, ss in (("a", 20), ("b", 100)):
    src = OUT / f"{name}720_10s.mp4"
    if not src.exists():
        proc.run_ffmpeg(["-y", "-v", "error", "-ss", str(ss)], [HERE / "media" / f"clip_{name}.mp4"],
                        ["-t", "10", "-vf", "scale=720:1280:flags=lanczos", "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", str(src)])
    for tag, kw in (("up", dict(upscale=True, target_size=(1080, 1920))), ("up_x2", dict(upscale=True)),
                    ("rife", dict(upscale=False, interpolate=True)), ("up_rife", dict(upscale=True, interpolate=True, target_size=(1080, 1920)))):
        if name == "b" and tag in ("up_x2", "rife"):
            continue
        dst = OUT / f"{name}_{tag}.mp4"
        r = E.enhance(src, dst, **kw)
        print(name, tag, r.skipped, r.seconds, r.frames_in, r.frames_out, r.notice)
        res[f"{name}_{tag}"] = {"seconds": r.seconds, "frames_in": r.frames_in, "frames_out": r.frames_out}
(OUT / "e2e.json").write_text(json.dumps(res, indent=1))
