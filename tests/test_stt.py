import shutil
import subprocess
import sys
import types
import wave

import numpy as np
import pytest

from sarah.config import MODELS_DIR
from sarah.stt import HINT, Transcriber


def test_hint_shows_each_kind_of_command():
    for word in ("Sarah", "open", "close", "maximize", "minimize", "restore", "move", "first workspace"):
        assert word in HINT


def test_transcribe_runs_offline_and_joins_the_text(monkeypatch, tmp_path):
    seen = {}

    class Model:
        def __init__(self, name, **kwargs):
            seen["model"] = (name, kwargs)

        def transcribe(self, audio, **kwargs):
            seen["call"] = (audio.dtype, float(audio.max()), kwargs)
            return iter([types.SimpleNamespace(text=" Hey Sarah,"), types.SimpleNamespace(text=" open files. ")]), None

    module = types.ModuleType("faster_whisper")
    module.WhisperModel = Model
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    transcriber = Transcriber(tmp_path, "Sarah")
    assert transcriber.transcribe(np.array([0, 16384], dtype=np.int16)) == "Hey Sarah, open files."
    assert seen["model"] == (
        "base.en",
        {"device": "cpu", "compute_type": "int8", "download_root": str(tmp_path), "local_files_only": True},
    )
    dtype, peak, kwargs = seen["call"]
    assert dtype == np.float32 and peak == 0.5
    assert kwargs == {"language": "en", "beam_size": 5, "hotwords": "Sarah", "vad_filter": False}
    transcriber.transcribe(np.array([0, 16384], dtype=np.int16), hint=False)  # a note: no words expected
    # and only the parts with a voice are read, as words would be made out of plain noise
    assert seen["call"][2] == {"language": "en", "beam_size": 5, "hotwords": None, "vad_filter": True}


def test_real_model_hears_synthetic_speech(tmp_path):
    if not shutil.which("espeak-ng") or not any(MODELS_DIR.glob("models--*")):
        pytest.skip("needs espeak-ng and `python -m sarah setup`")
    from scipy.signal import resample_poly

    path = tmp_path / "c.wav"
    subprocess.run(["espeak-ng", "-w", str(path), "open settings"], check=True)
    with wave.open(str(path)) as file:
        audio = np.frombuffer(file.readframes(file.getnframes()), np.int16)
        audio = resample_poly(audio, 16000, file.getframerate()).clip(-32768, 32767).astype(np.int16)
    assert "settings" in Transcriber(MODELS_DIR, HINT).transcribe(audio).lower()
