"""Command audio to text, on this computer."""

from pathlib import Path

import numpy as np

# Examples of what to expect, not a list of app names: on computer voices such a list
# confused the recogniser and did far worse than an example. Window commands are among
# the examples because they were then heard better when spoken with a Bangla accent.
HINT = (
    "Hey Sarah, open Claude. Sarah, close Chrome. Hey Sarah, maximize Terminal. "
    "Sarah, minimize this window. Hey Sarah, restore Files. Sarah, move this window to first workspace."
)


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

    def transcribe(self, audio: np.ndarray, hint: bool = True) -> str:
        """The words in `audio`, of any length. Without `hint` for free speech, such as a note:
        the example commands could put their words into it, and only the parts with a voice are
        read, as words would be made out of plain noise."""
        segments, _ = self._model.transcribe(
            audio.astype(np.float32) / 32768.0,
            language="en",
            beam_size=5,
            hotwords=self._hotwords if hint else None,
            vad_filter=not hint,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
