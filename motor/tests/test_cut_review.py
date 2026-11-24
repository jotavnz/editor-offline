"""Regression tests for the Phase 1 review findings: (1) the review flagged silences right after the cut pass removed
silences (two different thresholds, and snapping to a transcriber's stretched word end put the pause back);
(2) the rendered draft was ~0.2 s longer than the sum of the kept spans (per-cut frame rounding)."""
import datetime
import json
import unittest
from fractions import Fraction

from tests import support as S
from bmedit import auto, cuts, perf, project, proc, review

TODAY = datetime.date(2026, 11, 24)
STYLE = {"silence": {"noise_db": -32, "min_silence": 0.28, "pad": 0.06, "min_seg": 0.4, "max_hold": 5.0},
         "rules": {"max_silence_spoken": 0.25}, "audio": {"lufs": -14.0, "true_peak": -1.0}}


def overshoot_backend(seconds, period, on, over):
    """Three words per tone burst; the last word's end is stretched `over` seconds into the pause, as real
    transcribers do (faster-whisper ended 'largas.' 0.36 s after the audio had gone quiet)."""
    def backend(wav, lang, prompt):
        words, segs, b, k = [], [], 0.0, 0
        sents = S.SENTENCES
        while b < seconds - 0.2:
            sent = sents[k % len(sents)][:3]
            step = (on - 0.2) / len(sent)
            ws = []
            for i, t in enumerate(sent):
                s = b + 0.1 + i * step
                ws.append({"word": t, "start": s, "end": s + step - 0.02 + (over if i == len(sent) - 1 else 0.0)})
            words += ws
            segs.append({"start": ws[0]["start"], "end": ws[-1]["end"], "text": " ".join(sent)})
            b += period
            k += 1
        return {"segments": segs, "words": words, "duration": float(seconds)}
    return backend


class Policy(unittest.TestCase):
    def test_one_source_of_truth_for_cut_and_review(self):
        pol = cuts.silence_policy(STYLE)
        self.assertEqual(pol["limit"], 0.25)
        self.assertEqual(pol["detect_min"], 0.25)          # the old 0.28 left 0.25-0.28 pauses that the review then flagged
        self.assertTrue(pol["consistent"])
        loose = {**STYLE, "rules": {"max_silence_spoken": 0.5}}
        self.assertEqual(cuts.silence_policy(loose)["detect_min"], 0.28)
        norule = {k: v for k, v in STYLE.items() if k != "rules"}
        self.assertEqual(cuts.silence_policy(norule)["limit"], 0.28)
        tight = {**STYLE, "silence": {**STYLE["silence"], "pad": 0.15}}
        self.assertFalse(cuts.silence_policy(tight)["consistent"])

    def test_review_counts_with_the_styles_limit(self):
        m = {"duration": 10.0, "lufs": -14.0, "true_peak": -1.5, "silences": [{"start": 1, "duration": 0.3}, {"start": 5, "duration": 0.27}]}
        sil = [c for c in review.semaphore(m, {**STYLE, "subtitles": {"y": 0.6}}, {"subtitles": False}, 10.0) if c["check"] == "silences"][0]
        self.assertEqual(sil["status"], "warn")
        self.assertIn("2 silencio", sil["detail"])
        lax = {**STYLE, "rules": {"max_silence_spoken": 0.29}, "subtitles": {"y": 0.6}}
        sil = [c for c in review.semaphore(m, lax, {"subtitles": False}, 10.0) if c["check"] == "silences"][0]
        self.assertIn("1 silencio", sil["detail"])

    def test_quantize_is_outward_on_the_frame_grid_and_merges_touching_spans(self):
        q = cuts.quantize_keep([(0.602, 2.26), (2.26, 3.0), (3.5, 3.9)], 30, 10.0)
        for a, b in q:
            self.assertAlmostEqual(a * 30, round(a * 30), places=6)
            self.assertAlmostEqual(b * 30, round(b * 30), places=6)
        self.assertEqual(len(q), 2)
        self.assertLessEqual(q[0][0], 0.602)
        self.assertGreaterEqual(q[0][1], 3.0)
        self.assertEqual(cuts.quantize_keep([(0.1, 0.5)], None, 5.0), [(0.1, 0.5)])

    def test_boundary_in_proven_silence_is_not_snapped_to_a_stretched_word_end(self):
        words = [{"word": "largas", "start": 13.94, "end": 14.64}]
        segs = [(12.0, 14.344)]                      # keep ends 0.06 into a silence that starts at 14.284
        self.assertEqual(cuts.snap_to_word_gaps(segs, words, []), [(12.0, 14.64)])              # old behaviour: pause restored
        self.assertEqual(cuts.snap_to_word_gaps(segs, words, [], [(14.284, 15.1)]), [(12.0, 14.344)])
        mid = [(12.0, 14.1)]                         # a boundary inside speech is still pushed to the word edge
        self.assertEqual(cuts.snap_to_word_gaps(mid, words, [], [(14.284, 15.1)]), [(12.0, 14.64)])


class Rendered(unittest.TestCase):
    def _run(self, name, period, on, over, seconds=14):
        clip = S.make_clip(S.tmpdir(f"cr-{name}") / "c.mp4", seconds=seconds, burst=(period, on))
        ws = S.make_workspace("agency", name=f"cr-ws-{name}")
        res = auto.run_auto(clip, ws, "cliente-demo", name, "hablado", "base-barketing", today=TODAY, mode="cpu_only",
                            backend=overshoot_backend(seconds, period, on, over), report=False)
        return res, project.load(res["project_dir"])

    def test_no_pause_left_after_cutting_even_with_stretched_word_ends(self):
        res, p = self._run("estirada", 2.0, 1.6, 0.3)           # 0.4 s pauses, words stretched 0.3 s into them
        sil = [c for c in res["checks"] if c["check"] == "silences"][0]
        self.assertEqual(sil["status"], "ok", sil)
        self.assertEqual(p.data["review"]["measured"]["silences"], [])
        self.assertGreaterEqual(len(p.data["cuts"]), 3)

    def test_pauses_between_the_old_and_new_threshold_are_cut(self):
        res, p = self._run("umbral", 1.5, 1.22, 0.0)            # 0.28 s pauses (>= 0.25 limit, they sat at the old 0.28 edge)
        sil = [c for c in res["checks"] if c["check"] == "silences"][0]
        self.assertEqual(sil["status"], "ok", sil)
        self.assertGreaterEqual(len(p.data["cuts"]), 3)

    def test_rendered_length_matches_the_plan_within_the_stated_tolerance(self):
        res, p = self._run("duracion", 2.0, 1.6, 0.3, seconds=20)
        self.assertGreater(len(res["keep"]), 5)
        for s, e in res["keep"]:                                # every span is a whole number of frames
            self.assertAlmostEqual(s * 30, round(s * 30), places=2)
            self.assertAlmostEqual(e * 30, round(e * 30), places=2)
        dur = [c for c in res["checks"] if c["check"] == "duration"][0]
        self.assertEqual(dur["status"], "ok", dur)
        draft = str(p.work / "draft.mp4")
        info = proc.probe_media(draft)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        frames = int(v["nb_frames"])
        self.assertAlmostEqual(frames / float(Fraction(v["avg_frame_rate"])), res["duration_out"], delta=1 / 30 + 1e-6)
        m = p.data["review"]["measured"]
        self.assertAlmostEqual(m["video_duration"], res["duration_out"], delta=1 / 30)
        pcm = proc.run_ffmpeg(["-loglevel", "error"], [draft], ["-vn", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"], binary_stdout=True).stdout
        self.assertAlmostEqual(len(pcm) / 4 / 48000, res["duration_out"], delta=review.DURATION_TOLERANCE_S)   # decoded audio too
        self.assertAlmostEqual(m["duration"], res["duration_out"], delta=review.DURATION_TOLERANCE_S)
        # the container is longer only by the AAC priming/padding (<= 0.15 s), which is why it is not what the check uses
        self.assertGreaterEqual(m["container_duration"], m["video_duration"] - 1e-3)
        self.assertLessEqual(m["container_duration"] - m["video_duration"], 0.15)


if __name__ == "__main__":
    unittest.main()
