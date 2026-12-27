import os

import numpy as np
import pytest

from sarah.audio import FRAME, PANEL_IGNORED, Microphone, MicrophoneError, RingBuffer, SpeechDetector


def frame(value):
    return np.full(FRAME, value, dtype=np.int16)


def test_ring_buffer_keeps_the_last_frames():
    buffer = RingBuffer(0.16)
    for value in (1, 2, 3):
        buffer.add(frame(value))
    joined = buffer.get()
    assert joined.dtype == np.int16
    assert np.array_equal(joined, np.concatenate([frame(2), frame(3)]))


def test_empty_and_cleared_ring_buffer():
    buffer = RingBuffer(1.0)
    assert len(buffer.get()) == 0
    buffer.add(frame(1))
    buffer.clear()
    assert len(buffer.get()) == 0


@pytest.mark.parametrize("score,speech", [(0.6, True), (0.4, False)])
def test_speech_detector_threshold(score, speech):
    class Vad:
        def predict(self, x, frame_size):
            return score

    assert SpeechDetector(vad=Vad())(frame(0)) is speech


class FakeStream:
    def __init__(self, callback):
        self.callback = callback
        self.closed = False

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        self.closed = True

    def deliver(self, value):
        self.callback(frame(value).tobytes(), FRAME, None, None)


def open_mic(timeout=0.01):
    streams = []

    def factory(callback):
        streams.append(FakeStream(callback))
        return streams[0]

    return Microphone(stream_factory=factory, timeout=timeout), streams


def test_microphone_yields_frames_and_closes():
    mic, streams = open_mic()
    with mic:
        streams[0].deliver(7)
        assert np.array_equal(next(mic.frames()), frame(7))
    assert streams[0].closed


def test_flush_drops_queued_audio():
    mic, streams = open_mic()
    with mic:
        streams[0].deliver(1)
        mic.flush()
        streams[0].deliver(2)
        assert np.array_equal(next(mic.frames()), frame(2))


def test_silent_microphone_is_an_error():
    mic, _ = open_mic()
    with mic, pytest.raises(MicrophoneError):
        next(mic.frames())


def test_unopenable_microphone_is_an_error():
    def factory(callback):
        raise OSError("no device")

    with pytest.raises(MicrophoneError, match="no device"):
        Microphone(stream_factory=factory).__enter__()


class LabelStream:
    """Records the PipeWire setting in force as the stream is made and started."""

    def __init__(self, seen):
        self.seen = seen
        seen.append(os.environ.get("PIPEWIRE_PROPS"))

    def start(self):
        self.seen.append(os.environ.get("PIPEWIRE_PROPS"))

    def stop(self):
        pass

    def close(self):
        pass


@pytest.mark.parametrize("before", [None, "{ node.latency = 1024 }"])
def test_label_applies_only_while_the_stream_opens(monkeypatch, before):
    if before is None:
        monkeypatch.delenv("PIPEWIRE_PROPS", raising=False)
    else:
        monkeypatch.setenv("PIPEWIRE_PROPS", before)
    seen = []
    with Microphone(lambda callback: LabelStream(seen), label=PANEL_IGNORED):
        # apps opened now must not inherit it
        assert os.environ.get("PIPEWIRE_PROPS") == before
    assert seen == ['{ application.id = "org.gnome.VolumeControl" }'] * 2


def test_label_is_removed_when_the_microphone_fails(monkeypatch):
    monkeypatch.delenv("PIPEWIRE_PROPS", raising=False)

    def broken(callback):
        raise RuntimeError("no device")

    with pytest.raises(MicrophoneError):
        with Microphone(broken, label=PANEL_IGNORED):
            pass
    assert "PIPEWIRE_PROPS" not in os.environ


def test_no_label_leaves_the_environment_alone(monkeypatch):
    monkeypatch.delenv("PIPEWIRE_PROPS", raising=False)
    seen = []
    with Microphone(lambda callback: LabelStream(seen)):
        pass
    assert seen == [None, None]
