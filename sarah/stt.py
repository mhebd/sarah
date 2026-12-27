"""Command audio to text, on this computer."""

from pathlib import Path

import numpy as np

# An example of what to expect. Measured on computer voices, this beat a list of the
# installed app names by a wide margin, which confused the recogniser.
HINT = "Hey Sarah, open Claude. Sarah, launch Chrome. Hey Sarah, start Settings."


class Transcriber:
    def __init__(self, download_root: Path, hotwords: str):
        from faster_whisper import WhisperModel

        self._model = WhisperModel(
            "base.en",
            device="cpu",
            compute_type="int8",
            download_root=str(download_root),
            local_files_only=True,
        )
        self._hotwords = hotwords

    def transcribe(self, audio: np.ndarray) -> str:
        segments, _ = self._model.transcribe(
            audio.astype(np.float32) / 32768.0,
            language="en",
            beam_size=1,
            hotwords=self._hotwords,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
