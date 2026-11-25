"""Level 2 "Calidad maxima" (enhance_ai): pins, command shape, skip notice, planning, and -- when the GPU and the pinned
Real-ESRGAN/RIFE builds are present -- a tiny synthetic clip end to end (size, frame count, audio, chunk seams, cancel).
GPU tests are skipped automatically when no Vulkan device or tools are available."""
import json
import os
import re
import threading
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import enhance_ai as E, proc

HAVE_GPU = bool(E.gpu_device())


def stream(path, what="v:0", entries="width,height,nb_read_frames,r_frame_rate,duration"):
    r = proc.run([proc.ffprobe_path(), "-v", "error", "-count_frames", "-select_streams", what, "-show_entries",
                  f"stream={entries}", "-of", "json", "-protocol_whitelist", "file,pipe", "-i", "file:" + str(path)])
    return json.loads(r.stdout)["streams"][0]


class Pins(unittest.TestCase):
    def fake(self, tmp, files, extra_exec=None):
        d = tmp / "bin"
        (d / "models").mkdir(parents=True)
        for rel, content in files.items():
            (d / rel).write_bytes(content)
        if extra_exec:
            (d / extra_exec).write_bytes(b"evil")
        import hashlib
        pins = {"dir": "x", "exe": "t.exe", "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
        return d, pins

    def locate(self, d, pins, needed=("models/m.bin",)):
        with mock.patch.object(E, "_pins", return_value=pins), mock.patch.dict(os.environ, {"BMEDIT_TESTTOOL": str(d)}):
            E._OK.clear()
            return E._locate("k", "BMEDIT_TESTTOOL", list(needed))

    FILES = {"t.exe": b"exe", "vcomp140.dll": b"dll", "models/m.bin": b"model"}

    def test_accepts_pinned_files(self):
        d, pins = self.fake(S.tmpdir("enh-pins-ok"), self.FILES)
        self.assertEqual(self.locate(d, pins)["exe"], str(d / "t.exe"))

    def test_rejects_modified_exe(self):
        d, pins = self.fake(S.tmpdir("enh-pins-exe"), self.FILES)
        (d / "t.exe").write_bytes(b"tampered")
        with self.assertRaisesRegex(E.EnhanceError, "SHA-256"):
            self.locate(d, pins)

    def test_rejects_modified_model(self):
        d, pins = self.fake(S.tmpdir("enh-pins-model"), self.FILES)
        (d / "models" / "m.bin").write_bytes(b"tampered")
        with self.assertRaisesRegex(E.EnhanceError, "SHA-256"):
            self.locate(d, pins)

    def test_rejects_unpinned_dll_next_to_exe(self):
        d, pins = self.fake(S.tmpdir("enh-pins-dll"), self.FILES, extra_exec="version.dll")
        with self.assertRaisesRegex(E.EnhanceError, "no fijado"):
            self.locate(d, pins)

    def test_rejects_file_not_in_pins(self):
        d, pins = self.fake(S.tmpdir("enh-pins-miss"), self.FILES)
        (d / "models" / "other.bin").write_bytes(b"x")
        with self.assertRaisesRegex(E.EnhanceError, "no esta fijado"):
            self.locate(d, pins, needed=("models/other.bin",))

    def test_missing_install(self):
        with mock.patch.object(E, "_pins", return_value={"dir": "zz", "exe": "t.exe", "files": {"t.exe": "0"}}), \
                mock.patch.dict(os.environ, {"BMEDIT_TESTTOOL": str(S.tmpdir("enh-empty"))}):
            with self.assertRaisesRegex(E.EnhanceError, "no esta instalado"):
                E._locate("k", "BMEDIT_TESTTOOL", [])

    def test_real_pins_present_in_tools_json(self):
        for key in ("realesrgan_ncnn", "rife_ncnn"):
            p = proc._load_pins()[key]
            self.assertTrue(p["exe"] in p["files"] and "vcomp140.dll" in p["files"])
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in p["files"].values()))
        self.assertIn(f"models/{E.UPSCALE_MODELS['fast'][0]}.bin", proc._load_pins()["realesrgan_ncnn"]["files"])
        self.assertIn(f"{E.RIFE_MODEL}/flownet.bin", proc._load_pins()["rife_ncnn"]["files"])


class Commands(unittest.TestCase):
    def test_esrgan_is_an_argument_list_with_enumerated_model(self):
        c = E.esrgan_command("C:/x/e.exe", "C:/x", "C:/in", "C:/out", "fast")
        self.assertIsInstance(c, list)
        self.assertEqual(c[c.index("-n") + 1], "realesr-animevideov3-x2")
        self.assertEqual(c[c.index("-s") + 1], "2")
        self.assertTrue(all(isinstance(a, str) for a in c))

    def test_unknown_quality_is_rejected(self):
        with self.assertRaises(E.EnhanceError):
            E.esrgan_command("e", "d", "i", "o", "../../evil")

    def test_rife_asks_for_double_the_frames(self):
        c = E.rife_command("C:/x/r.exe", "C:/x", "C:/in", "C:/out", 600)
        self.assertEqual(c[c.index("-n") + 1], "600")
        self.assertIn(E.RIFE_MODEL, c[c.index("-m") + 1])

    def test_commands_run_through_proc_without_shell(self):
        with self.assertRaises(TypeError):
            proc.run("realesrgan-ncnn-vulkan.exe -i a -o b")


class Planning(unittest.TestCase):
    def test_estimate_scales_with_duration_and_steps(self):
        a = E.estimate(60, 30, upscale=True)
        b = E.estimate(60, 30, upscale=True, interpolate=True)
        self.assertGreater(b, a)
        self.assertAlmostEqual(E.estimate(120, 30), 2 * E.estimate(60, 30), delta=0.2)
        self.assertGreater(E.estimate(10, 30, quality="photo"), 10 * E.estimate(10, 30, quality="fast"))

    def test_should_offer(self):
        self.assertEqual(E.should_offer({"w": 720, "h": 1280, "fps": Fraction(30)}), {"upscale": True, "interpolate": True})
        self.assertEqual(E.should_offer({"w": 1080, "h": 1920, "fps": Fraction(60)}), {"upscale": False, "interpolate": False})

    def test_inspect_rejects_vfr(self):
        info = {"streams": [{"codec_type": "video", "width": 720, "height": 1280, "r_frame_rate": "30/1", "avg_frame_rate": "20/1"}],
                "format": {"duration": "5"}}
        with mock.patch.object(proc, "probe_media", return_value=info):
            with self.assertRaisesRegex(E.EnhanceError, "variable"):
                E.inspect("x.mp4")

    def test_inspect_rejects_hdr_and_10bit(self):
        base = {"codec_type": "video", "width": 720, "height": 1280, "r_frame_rate": "30/1", "avg_frame_rate": "30/1"}
        for extra, msg in (({"color_transfer": "smpte2084"}, "HDR"), ({"pix_fmt": "yuv420p10le"}, "10 bits")):
            with mock.patch.object(proc, "probe_media", return_value={"streams": [{**base, **extra}], "format": {"duration": "5"}}):
                with self.assertRaisesRegex(E.EnhanceError, msg):
                    E.inspect("x.mp4")


class Skip(unittest.TestCase):
    def test_no_gpu_means_skip_with_notice_and_no_output(self):
        src = S.make_clip(S.tmpdir("enh-skip") / "a.mp4", seconds=1, size="64x96")
        dst = src.with_name("out.mp4")
        with mock.patch.object(E, "gpu_device", return_value=None):
            r = E.enhance(src, dst, upscale=True)
        self.assertTrue(r.skipped)
        self.assertEqual(r.path, str(src))
        self.assertIn("original", r.notice)
        self.assertFalse(dst.exists())

    def test_missing_tools_means_skip(self):
        src = S.make_clip(S.tmpdir("enh-skip2") / "a.mp4", seconds=1, size="64x96")
        with mock.patch.object(E, "gpu_device", return_value="Fake GPU"), \
                mock.patch.object(E, "locate_esrgan", side_effect=E.EnhanceError("no esta instalado")):
            r = E.enhance(src, src.with_name("o.mp4"), upscale=True)
        self.assertTrue(r.skipped)
        self.assertIn("no esta disponible", r.notice)

    def test_nothing_requested(self):
        src = S.make_clip(S.tmpdir("enh-skip3") / "a.mp4", seconds=1, size="64x96")
        self.assertTrue(E.enhance(src, src.with_name("o.mp4"), upscale=False, interpolate=False).skipped)

    def test_software_renderer_is_not_a_gpu(self):
        self.assertTrue(E.SOFTWARE_GPU.search("llvmpipe (LLVM 15.0.7, 256 bits)"))
        self.assertFalse(E.SOFTWARE_GPU.search("AMD Radeon RX 6800 XT"))


@unittest.skipUnless(HAVE_GPU, "no Vulkan GPU or pinned Real-ESRGAN/RIFE not installed")
class RealRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = S.tmpdir("enh-real")
        cls.src = S.make_clip(cls.dir / "src.mp4", seconds=1, size="180x320", burst=(3.0, 2.0))   # 30 frames, AAC audio
        cls.n = int(stream(cls.src)["nb_read_frames"])

    def test_upscale_x2_keeps_frames_audio_and_duration(self):
        dst = self.dir / "up.mp4"
        r = E.enhance(self.src, dst, upscale=True)
        self.assertFalse(r.skipped, r.notice)
        v = stream(dst)
        self.assertEqual((v["width"], v["height"]), (360, 640))
        self.assertEqual(int(v["nb_read_frames"]), self.n)
        self.assertEqual(stream(dst, "a:0", "codec_name")["codec_name"], "aac")
        self.assertAlmostEqual(float(stream(self.src, "a:0", "duration")["duration"]), float(stream(dst, "a:0", "duration")["duration"]), delta=0.05)

    def test_upscale_to_target_size(self):
        dst = self.dir / "up_t.mp4"
        E.enhance(self.src, dst, upscale=True, target_size=(270, 480))
        v = stream(dst)
        self.assertEqual((v["width"], v["height"]), (270, 480))

    def test_interpolate_doubles_frames_and_fps(self):
        dst = self.dir / "rife.mp4"
        r = E.enhance(self.src, dst, upscale=False, interpolate=True)
        v = stream(dst)
        self.assertEqual(int(v["nb_read_frames"]), 2 * self.n)
        self.assertEqual(Fraction(v["r_frame_rate"]), 60)
        self.assertEqual((v["width"], v["height"]), (180, 320))
        self.assertEqual(r.frames_out, 2 * self.n)

    def test_chunk_seams_do_not_lose_or_repeat_frames(self):
        dst = self.dir / "chunks.mp4"
        calls = []
        E.enhance(self.src, dst, upscale=True, interpolate=True, chunk_frames=7, progress=lambda d, t, s: calls.append(d))
        self.assertEqual(int(stream(dst)["nb_read_frames"]), 2 * self.n)
        self.assertEqual(calls[-1], self.n)
        self.assertEqual(calls, sorted(set(calls)))
        # even output frames are the original frames: SSIM against the source (scaled back, one frame in two) stays high
        r = proc.run_ffmpeg(["-v", "info"], [dst, self.src],
                            ["-filter_complex", "[0:v]select='not(mod(n,2))',scale=180:320:flags=lanczos,setpts=N/30/TB[a];[1:v]setpts=N/30/TB[b];[a][b]ssim",
                             "-f", "null", "-"])
        m = re.search(r"All:([0-9.]+)", r.stderr)
        self.assertTrue(m and float(m.group(1)) > 0.9, r.stderr[-300:])

    def test_cancel_removes_temp_files_and_output(self):
        dst = self.dir / "cancel.mp4"
        work = S.tmpdir("enh-cancel-work")
        ev = threading.Event()
        ev.set()
        with self.assertRaises(proc.Cancelled):
            E.enhance(self.src, dst, upscale=True, cancel=ev, work_dir=work)
        self.assertFalse(dst.exists())
        self.assertFalse(Path(str(dst) + ".part.mp4").exists())
        self.assertEqual(list(work.iterdir()), [])
        self.assertIsNone(getattr(proc._TLS, "cancel", None))     # token restored

    def test_cancel_in_the_middle(self):
        dst = self.dir / "cancel2.mp4"
        work = S.tmpdir("enh-cancel2-work")
        ev = threading.Event()
        with self.assertRaises(proc.Cancelled):
            E.enhance(self.src, dst, upscale=True, chunk_frames=8, cancel=ev, work_dir=work,
                      progress=lambda d, t, s: ev.set())          # cancel after the first chunk
        self.assertFalse(dst.exists())
        self.assertEqual(list(work.iterdir()), [])

    def test_source_with_awkward_name(self):
        odd = self.dir / "a'b [1];x=y,z 100% ñandú.mp4"
        odd.write_bytes(self.src.read_bytes())
        dst = self.dir / "odd out ñ.mp4"
        r = E.enhance(odd, dst, upscale=True)
        self.assertFalse(r.skipped)
        self.assertTrue(dst.is_file())

    def test_fast_clip_over_50_fps_skips_interpolation(self):
        src = S.make_clip(self.dir / "f60.mp4", seconds=1, size="64x96", vf="fps=60")
        r = E.enhance(src, self.dir / "f60o.mp4", upscale=False, interpolate=True)
        self.assertTrue(r.skipped)


if __name__ == "__main__":
    unittest.main()
