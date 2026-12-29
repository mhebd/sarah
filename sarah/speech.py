"""Speaking with a natural (Piper) voice, made and played from memory."""

from pathlib import Path

from sarah.voices import VOICES_DIR, get_voice, is_installed


def _load_piper(model: Path):
    from piper_tts import PiperVoice

    return PiperVoice.load(model)  # its settings file sits beside it


def _output(sample_rate: int):
    import sounddevice

    return sounddevice.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16")


class Speaker:
    def __init__(self, key: str, folder: Path = VOICES_DIR, load=_load_piper, output=_output):
        self._info = get_voice(key)
        self._folder, self._load, self._output = folder, load, output
        self._voice = None

    def load(self) -> bool:
        """Read the voice now, so the first reply is not late. False if it cannot be used."""
        if self._voice is None:
            if not is_installed(self._info, self._folder):
                return False
            try:
                self._voice = self._load(self._folder / self._info.model.name)
            except Exception:  # whatever the engine raises
                return False
        return True

    def say(self, text: str) -> bool:
        """Speak, returning when the sound has finished. False if it could not."""
        if not self.load():
            return False
        stream = None
        try:
            try:
                for chunk in self._synthesize(text):
                    if stream is None:
                        stream = self._output(chunk.sample_rate)
                        stream.start()
                    stream.write(chunk.audio_int16_bytes)
            finally:
                if stream is not None:
                    stream.stop()  # waits for what was written to be heard
                    stream.close()
        except Exception:  # a broken voice or sound device must not stop SARAH
            return False
        return stream is not None

    def _synthesize(self, text: str):
        if self._info.speaker is None:
            return self._voice.synthesize(text)
        from piper_tts.config import SynthesisConfig

        return self._voice.synthesize(text, SynthesisConfig(speaker_id=self._info.speaker))
