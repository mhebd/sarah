"""Wake-phrase detection by comparing live audio with the user's own samples."""

import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sarah.audio import FRAME, SAMPLE_RATE, RingBuffer
from sarah.config import atomic_write

PHRASES = ("hey sarah", "sarah")
WINDOW_S = 2.0
RECENT_SPEECH_S = 0.5
HOP = 160  # the feature model counts in 10 ms steps
MIN_SAMPLES = 79 * HOP  # shortest clip it accepts


def subsequence_distance(template: np.ndarray, live: np.ndarray, end_slack: int = 4) -> float:
    """Cosine distance of the best alignment of `template` that ends at the end of `live`."""
    t = template / np.linalg.norm(template, axis=1, keepdims=True)
    heard = live / np.linalg.norm(live, axis=1, keepdims=True)
    cost = 1.0 - t @ heard.T
    acc = np.empty_like(cost)
    steps = np.ones(cost.shape)
    acc[0] = cost[0]  # the phrase may start anywhere
    for i in range(1, len(t)):
        for j in range(len(heard)):
            previous = [(acc[i - 1, j], steps[i - 1, j])]
            if j:
                previous += [
                    (acc[i - 1, j - 1], steps[i - 1, j - 1]),
                    (acc[i, j - 1], steps[i, j - 1]),
                ]
            total, length = min(previous, key=lambda p: p[0] / p[1])
            acc[i, j], steps[i, j] = total + cost[i, j], length + 1
    end = acc[-1] / steps[-1]
    return float(end[-end_slack:].min())  # and must end just now


def calibrate_threshold(positive: list[float], negative: list[float]) -> tuple[float, bool]:
    """A score threshold, and whether the voice stands clear of the background."""
    low = float(np.percentile(positive, 10))
    high = float(max(negative))
    if low > high:
        return (low + high) / 2, True
    return high + 0.01, False


class VoiceprintError(Exception):
    """The voiceprint is missing or cannot be read."""


@dataclass
class Voiceprint:
    """Numbers derived from the user's voice. Holds no audio."""

    templates: dict[str, list[np.ndarray]]
    thresholds: dict[str, float]

    def save(self, path: Path) -> None:
        arrays = {}
        for phrase, samples in self.templates.items():
            arrays[f"threshold__{phrase}"] = np.array(self.thresholds[phrase])
            for index, sample in enumerate(samples):
                arrays[f"{phrase}__{index}"] = sample
        with atomic_write(path) as file:
            np.savez(file, **arrays)

    @classmethod
    def load(cls, path: Path) -> "Voiceprint":
        try:
            with np.load(path, allow_pickle=False) as data:
                templates: dict[str, list[np.ndarray]] = {}
                thresholds: dict[str, float] = {}
                for key in data.files:
                    head, _, tail = key.partition("__")
                    if head == "threshold":
                        thresholds[tail] = float(data[key])
                    else:
                        templates.setdefault(head, []).append(data[key])
        except (OSError, EOFError, ValueError, TypeError, AttributeError, zipfile.BadZipFile) as error:
            raise VoiceprintError(f"cannot read {path}: {error}") from error
        if not templates or set(templates) != set(thresholds):
            raise VoiceprintError(f"{path} is incomplete")
        return cls(templates, thresholds)


class Embedder:
    """Audio to speech features, using openWakeWord's embedding model."""

    def __init__(self):
        from openwakeword.utils import AudioFeatures

        self._features = AudioFeatures(inference_framework="onnx")

    def __call__(self, audio: np.ndarray) -> np.ndarray:
        # Some lengths that are not whole 10 ms steps crash the library. Trim or pad
        # at the front, so the end of the clip (where the phrase ends) is untouched.
        if len(audio) < MIN_SAMPLES:
            audio = np.pad(audio, (MIN_SAMPLES - len(audio), 0))
        audio = audio[len(audio) % HOP :]
        return self._features.embed_clips(audio[None, :])[0]


class WakeDetector:
    def __init__(self, voiceprint: Voiceprint, embed, phrases: list[str], threshold_offset: float = 0.0):
        self._voiceprint = voiceprint
        self._embed = embed
        self._phrases = [p for p in phrases if p in voiceprint.templates]
        self._offset = threshold_offset
        self._buffer = RingBuffer(WINDOW_S)
        self._recent = round(RECENT_SPEECH_S * SAMPLE_RATE / FRAME)
        self.last_scores: dict[str, float] = {}
        self.reset()

    def reset(self) -> None:
        self._buffer.clear()
        self._quiet = self._recent + 1  # no speech heard yet

    def process(self, frame: np.ndarray, is_speech: bool) -> str | None:
        """Take one frame; return the wake phrase just heard, if any."""
        self._buffer.add(frame)
        self._quiet = 0 if is_speech else self._quiet + 1
        if self._quiet > self._recent or not self._phrases:
            return None
        audio = self._buffer.get()
        missing = round(WINDOW_S * SAMPLE_RATE) - len(audio)
        live = self._embed(np.pad(audio, (max(missing, 0), 0)))

        best, best_margin = None, 0.0
        for phrase in self._phrases:
            score = max(
                1.0 - subsequence_distance(sample, live)
                for sample in self._voiceprint.templates[phrase]
            )
            self.last_scores[phrase] = score
            margin = score - (self._voiceprint.thresholds[phrase] + self._offset)
            if margin >= 0 and (best is None or margin > best_margin):
                best, best_margin = phrase, margin
        if best:
            self.reset()
        return best
