"""Installed layout (ADR-017, task 2.7): the faster-whisper model lives in the read-only data folder
(C:\ProgramData\BMEdit\models\faster-whisper-medium) and is found through BMEDIT_FASTER_WHISPER_DIR, never downloaded."""
import os
import unittest
from unittest import mock

from tests import support as S
from bmedit import transcribe


def _model(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.bin").write_bytes(b"x")
    (folder / "config.json").write_text("{}", encoding="utf-8")
    return folder


class FasterWhisperLocation(unittest.TestCase):
    def setUp(self):
        self.d = S.tmpdir("model-location")
        self.hf = self.d / "hf-vacio"
        self.hf.mkdir()

    def test_env_folder_is_used_before_the_hf_cache(self):
        m = _model(self.d / "models" / "faster-whisper-medium")
        with mock.patch.dict(os.environ, {"BMEDIT_FASTER_WHISPER_DIR": str(self.d / "models"), "HF_HOME": str(self.hf)}):
            self.assertEqual(transcribe.find_local_model("medium"), m)

    def test_explicit_path_still_wins(self):
        _model(self.d / "models" / "faster-whisper-medium")
        other = _model(self.d / "otro")
        with mock.patch.dict(os.environ, {"BMEDIT_FASTER_WHISPER_DIR": str(self.d / "models"), "HF_HOME": str(self.hf)}):
            self.assertEqual(transcribe.find_local_model("medium", other), other)

    def test_missing_model_in_env_folder_is_reported_not_downloaded(self):
        (self.d / "models").mkdir()
        with mock.patch.dict(os.environ, {"BMEDIT_FASTER_WHISPER_DIR": str(self.d / "models"), "HF_HOME": str(self.hf)}):
            with self.assertRaises(transcribe.ModelNotFound):
                transcribe.find_local_model("medium")

    def test_relative_env_folder_is_ignored(self):
        with mock.patch.dict(os.environ, {"BMEDIT_FASTER_WHISPER_DIR": "models", "HF_HOME": str(self.hf)}):
            with self.assertRaises(transcribe.ModelNotFound):
                transcribe.find_local_model("medium")


if __name__ == "__main__":
    unittest.main()
