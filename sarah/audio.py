"""Microphone frames, a short rolling buffer and speech detection."""

import os
import queue
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager

import numpy as np

SAMPLE_RATE = 16000
FRAME = 1280  # 80 ms
# GNOME shows no microphone icon for this volume tool, which also "records"
PANEL_IGNORED = "org.gnome.VolumeControl"


class MicrophoneError(Exception):
    """The microphone cannot be opened or has stopped sending audio."""


class RingBuffer:
    """The last `seconds` of audio, in memory only."""

    def __init__(self, seconds: float):
        self._frames: deque[np.ndarray] = deque(maxlen=round(seconds * SAMPLE_RATE / FRAME))

    def add(self, frame: np.ndarray) -> None:
        self._frames.append(frame)

    def get(self) -> np.ndarray:
        if not self._frames:
            return np.zeros(0, dtype=np.int16)
        return np.concatenate(self._frames)

    def clear(self) -> None:
        self._frames.clear()


def _default_stream(callback):
    import sounddevice

    return sounddevice.RawInputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME, callback=callback
    )


@contextmanager
def _stream_label(label: str | None) -> Iterator[None]:
    """Name streams opened inside the block. Restored after, so opened apps do not inherit it."""
    if label is None:
        yield
        return
    before = os.environ.get("PIPEWIRE_PROPS")
    os.environ["PIPEWIRE_PROPS"] = f'{{ application.id = "{label}" }}'
    try:
        yield
    finally:
        if before is None:
            del os.environ["PIPEWIRE_PROPS"]
        else:
            os.environ["PIPEWIRE_PROPS"] = before


class Microphone:
    def __init__(self, stream_factory=_default_stream, timeout: float = 5.0, label: str | None = None):
        self._factory = stream_factory
        self._label = label
        self._timeout = timeout
        self._queue: queue.Queue[np.ndarray] = queue.Queue()
        self._stream = None

    def __enter__(self) -> "Microphone":
        try:
            with _stream_label(self._label):
                self._stream = self._factory(self._receive)
                self._stream.start()
        except Exception as error:  # PortAudio raises its own exception types
            raise MicrophoneError(f"cannot open the microphone: {error}") from error
        return self

    def __exit__(self, *exc_info) -> None:
        self._stream.stop()
        self._stream.close()

    def _receive(self, indata, frames, time, status) -> None:
        self._queue.put(np.frombuffer(bytes(indata), dtype=np.int16))

    def frames(self) -> Iterator[np.ndarray]:
        while True:
            try:
                yield self._queue.get(timeout=self._timeout)
            except queue.Empty:
                raise MicrophoneError("no audio from the microphone") from None

    def flush(self) -> None:
        while not self._queue.empty():
            self._queue.get_nowait()


class SpeechDetector:
    def __init__(self, vad=None, threshold: float = 0.5):
        if vad is None:
            from openwakeword.vad import VAD

            vad = VAD()
        self._vad = vad
        self._threshold = threshold

    def __call__(self, frame: np.ndarray) -> bool:
        return bool(self._vad.predict(frame, frame_size=640) >= self._threshold)
