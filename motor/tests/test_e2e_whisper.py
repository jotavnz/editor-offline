"""Slow end-to-end test with the real local faster-whisper model and a synthetic SAPI voice (no client footage).
Skip with BMEDIT_SKIP_SLOW=1."""
import datetime
import json
import os
import subprocess
import unittest
from pathlib import Path

from tests import support as S
from bmedit import auto, export, guard, proc, project, transcribe

TTS = S.MOTOR.parent / "spike" / "scripts" / "tts.ps1"


@unittest.skipIf(os.environ.get("BMEDIT_SKIP_SLOW") == "1", "lento")
class RealTranscription(unittest.TestCase):
    def test_full_pass_offline(self):
        try:
            transcribe.find_local_model("medium")
        except FileNotFoundError:
            self.skipTest("modelo local no disponible")
        if os.name != "nt" or not TTS.is_file():
            self.skipTest("voz SAPI no disponible")
        d = S.tmpdir("e2e")
        wav = d / "voz.wav"
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(TTS), "-Out", str(wav), "-Reps", "1"],
                           capture_output=True, text=True)
        if r.returncode != 0 or not wav.is_file():
            self.skipTest("no se pudo generar la voz sintetica")
        clip = d / "clip.mp4"
        res = proc.run_ffmpeg(["-y", "-loglevel", "error"], [("lavfi", "testsrc2=size=540x960:rate=30"), wav],
                              ["-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip)])
        self.assertEqual(res.returncode, 0, res.stderr)
        ws = S.make_workspace("agency", name="e2e-ws")
        guard.events.clear()
        guard.install()
        try:
            out = auto.run_auto(clip, ws, "cliente-demo", "borrador", "hablado", "base-barketing", today=datetime.date(2026, 11, 24), log=print)
        finally:
            ev = list(guard.events)
            guard.uninstall()
        self.assertEqual(ev, [])
        p = project.load(out["project_dir"])
        words = json.loads((p.work / "words.json").read_text(encoding="utf-8"))["words"]
        self.assertGreater(len(words), 30)
        self.assertEqual(p.data["status"], "draft")
        m = p.data["review"]["measured"]
        self.assertAlmostEqual(m["lufs"], -14.0, delta=0.5)
        self.assertLessEqual(m["true_peak"], -0.95)
        subs = (p.work / "subs.ass").read_text(encoding="utf-8")
        self.assertGreater(subs.count("Dialogue:"), 20)
        export.export_project(p.dir, approved=True)
        print("\nE2E timings:", json.dumps(out["timings"]), "in/out s:", round(out["duration_in"], 1), round(out["duration_out"], 1))
        print("Checks:", [(c["check"], c["status"]) for c in out["checks"]])
        print("Brand flags:", p.data["transcript"]["brand_flags"])
        print("Draft:", out["draft"])


if __name__ == "__main__":
    unittest.main()
