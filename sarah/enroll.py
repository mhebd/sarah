"""Live voice training, and a listener for tuning. Audio is never saved."""

import itertools
import time
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sarah.audio import FRAME, SAMPLE_RATE, RingBuffer
from sarah.wake import (
    PHRASES,
    WINDOW_S,
    Voiceprint,
    WakeDetector,
    calibrate_threshold,
    subsequence_distance,
)

FRAME_S = FRAME / SAMPLE_RATE
SAMPLES_PER_PHRASE = 8
LIVE_TRIES = 3
BACKGROUND_S = 30
LEAD_FRAMES = 5  # 0.4 s of quiet kept before a phrase
TAIL_FRAMES = 1  # about 0.1 s kept after it
END_FRAMES = 5  # 0.4 s of quiet ends a phrase
MIN_VOICED = 2  # 0.16 s: a quick "Sarah" registers as very little speech
MAX_VOICED = round(2.5 / FRAME_S)
WAIT_FRAMES = round(10 / FRAME_S)
END_POSITIONS = 7  # window ends tried when scoring a sample, as the detector would
NEAR_MISS = 0.03


def capture_phrase(
    frames: Iterator[np.ndarray], is_speech, history: RingBuffer | None = None, reject=None
) -> np.ndarray | None:
    """The next thing said, or None, after telling `reject` why."""
    lead: deque[np.ndarray] = deque(maxlen=LEAD_FRAMES)
    heard: list[np.ndarray] = []
    waited = quiet = voiced = 0
    for frame in frames:
        if history is not None:
            history.add(frame)
        speaking = is_speech(frame)
        if not heard:
            if speaking:
                heard = [*lead, frame]
                voiced = 1
            else:
                lead.append(frame)
                waited += 1
                if waited >= WAIT_FRAMES:
                    break
            continue
        heard.append(frame)
        if speaking:
            voiced += quiet + 1  # pauses inside the phrase count
            quiet = 0
        else:
            quiet += 1
            if quiet >= END_FRAMES:
                break
    if not MIN_VOICED <= voiced <= MAX_VOICED:
        if reject:
            reject("heard nothing" if not voiced else "too short" if voiced < MIN_VOICED else "too long")
        return None
    return np.concatenate(heard[: len(heard) - quiet + min(quiet, TAIL_FRAMES)])


def _window(audio: np.ndarray) -> np.ndarray:
    size = round(WINDOW_S * SAMPLE_RATE)
    audio = audio[-size:]
    return np.pad(audio, (size - len(audio), 0))


def _score(templates: list[np.ndarray], live: np.ndarray) -> float:
    return max(1.0 - subsequence_distance(sample, live) for sample in templates)


def _collect(mic, is_speech, phrase: str, say) -> list[tuple[np.ndarray, np.ndarray]]:
    """(the phrase alone, the sound leading up to it) for each try."""
    samples = []
    while len(samples) < SAMPLES_PER_PHRASE:
        say(f"Say '{phrase.title()}'  ({len(samples) + 1}/{SAMPLES_PER_PHRASE})")
        mic.flush()
        history = RingBuffer(WINDOW_S + END_POSITIONS * FRAME_S)
        reasons: list[str] = []
        clip = capture_phrase(mic.frames(), is_speech, history, reasons.append)
        if clip is None:
            why = reasons[0] if reasons else "no audio"
            say(f"  I didn't catch that ({why}). Say it again, once, then pause.")
        else:
            samples.append((clip, history.get()))
    return samples


def _try_live(mic, is_speech, detector: WakeDetector) -> str | None:
    """The phrase recognised in the next utterance. Reads until the speaker stops."""
    mic.flush()
    detector.reset()
    heard = None
    spoke, quiet = False, 0
    for frame in itertools.islice(mic.frames(), WAIT_FRAMES):
        speaking = is_speech(frame)
        wake = detector.process(frame, speaking)
        heard = heard or wake
        spoke = spoke or speaking
        quiet = 0 if speaking else quiet + 1
        if spoke and quiet >= 2 * END_FRAMES:
            break
    return heard


@dataclass(frozen=True)
class TrainingResult:
    voiceprint: Voiceprint
    clear: bool  # the background does not sound like the phrases
    missed: int  # quick checks that were not recognised

    @property
    def good(self) -> bool:
        return self.clear and self.missed == 0


def train_voiceprint(mic, is_speech, embed, say=print) -> TrainingResult:
    """Learn both wake phrases. Saves nothing: that is the caller's decision."""
    say("Voice training. Speak normally, and pause after each phrase.")
    samples = {phrase: _collect(mic, is_speech, phrase, say) for phrase in PHRASES}

    say(f"Now talk about anything, or play TV, for {BACKGROUND_S} seconds. Don't say 'Sarah'.")
    mic.flush()
    background = RingBuffer(WINDOW_S)
    windows = []
    for frame in itertools.islice(mic.frames(), round(BACKGROUND_S / FRAME_S)):
        background.add(frame)
        windows.append(background.get())
    say("Thank you. Working it out, this takes a few seconds...")

    templates = {p: [embed(clip) for clip, _ in samples[p]] for p in PHRASES}
    heard = [embed(_window(audio)) for audio in windows]
    thresholds, clear = {}, True
    for phrase in PHRASES:
        positive = []
        for index, (_, lead_up) in enumerate(samples[phrase]):
            others = templates[phrase][:index] + templates[phrase][index + 1 :]
            ends = (len(lead_up) - back * FRAME for back in range(END_POSITIONS))
            positive.append(
                max(_score(others, embed(_window(lead_up[:end]))) for end in ends if end > 0)
            )
        negative = [_score(templates[phrase], live) for live in heard]
        thresholds[phrase], separate = calibrate_threshold(positive, negative)
        if not separate:
            clear = False
            say(f"  '{phrase.title()}' sounds too close to the background talk.")

    voiceprint = Voiceprint(templates, thresholds)
    say("Now a quick check.")
    detector = WakeDetector(voiceprint, embed, list(PHRASES))
    missed = 0
    for phrase in PHRASES:
        for _ in range(LIVE_TRIES):
            say(f"Say '{phrase.title()}'")
            wake = _try_live(mic, is_speech, detector)
            missed += wake != phrase
            say("  recognised" if wake == phrase else "  not recognised")
    return TrainingResult(voiceprint, clear, missed)


def run_training(mic, is_speech, embed, out_path: Path, say=print) -> bool:
    """Train and save. False if background talk sounds too much like the phrases."""
    result = train_voiceprint(mic, is_speech, embed, say)
    result.voiceprint.save(out_path)
    say(f"Saved to {out_path}. No audio was kept.")
    if not result.clear:
        say("SARAH may struggle. Try training again somewhere quieter.")
    return result.clear


def wake_test(
    frames: Iterable[np.ndarray],
    is_speech,
    detector: WakeDetector,
    thresholds: dict[str, float],
    say=print,
) -> None:
    """Print each wake and near miss until Ctrl+C. Says nothing about what was heard."""
    say("Listening. Press Ctrl+C to stop.")
    wakes = count = quiet = 0
    best: tuple[float, str, float] | None = None  # margin, phrase, score
    try:
        for frame in frames:
            count += 1
            speaking = is_speech(frame)
            wake = detector.process(frame, speaking)
            quiet = 0 if speaking else quiet + 1
            if wake:
                wakes += 1
                best = None
                say(f"{time.strftime('%H:%M:%S')}  {wake}  score {detector.last_scores[wake]:.2f}")
                continue
            for phrase, score in detector.last_scores.items():
                margin = score - thresholds[phrase]
                if best is None or margin > best[0]:
                    best = (margin, phrase, score)
            if best and quiet >= 2 * END_FRAMES:
                margin, phrase, score = best
                if -NEAR_MISS <= margin < 0:
                    say(
                        f"{time.strftime('%H:%M:%S')}  near miss: {phrase} "
                        f"score {score:.2f}, needs {thresholds[phrase]:.2f}"
                    )
                best = None
                detector.last_scores.clear()
    except KeyboardInterrupt:
        pass
    minutes = count * FRAME_S / 60
    say(f"{wakes} wake{'' if wakes == 1 else 's'} in {minutes:.1f} minutes")
