import itertools

import numpy as np
import pytest

from sarah.audio import FRAME
from sarah.enroll import _try_live, capture_phrase, run_training, train_voiceprint, wake_test
from sarah.wake import Voiceprint

QUIET, HEY, PLAIN, TALK = 0, 1, 2, 9


def frames(value, count):
    return [np.full(FRAME, value, dtype=np.int16) for _ in range(count)]


def is_speech(frame):
    return bool(frame.any())


def utterance(value, length=8):
    return frames(QUIET, 8) + frames(value, length) + frames(QUIET, 5)


def fake_embed(audio):
    """One feature vector per 80 ms, different for each kind of sound."""
    chunks = audio[len(audio) % FRAME :].reshape(-1, FRAME)
    features = np.full((len(chunks), 96), 1e-3)
    for row, chunk in zip(features, chunks):
        row[int(chunk[0])] = 1.0
    return features


class FakeMic:
    def __init__(self, stream):
        self._stream = iter(stream)

    def frames(self):
        return self._stream

    def flush(self):
        pass


# capture_phrase


def test_keeps_a_little_quiet_around_the_phrase():
    clip = capture_phrase(iter(utterance(HEY, 10)), is_speech)
    values = [int(clip[i]) for i in range(0, len(clip), FRAME)]
    assert values == [QUIET] * 5 + [HEY] * 10 + [QUIET]


@pytest.mark.parametrize("length", [1, 33])
def test_rejects_too_short_and_too_long(length):
    stream = iter(utterance(HEY, length) + frames(TALK, 1))
    assert capture_phrase(stream, is_speech) is None
    assert int(next(stream)[0]) == TALK  # the whole utterance was used up


def test_gives_up_when_nothing_is_said():
    assert capture_phrase(iter(frames(QUIET, 500)), is_speech) is None


def test_keeps_a_quickly_said_word():
    clip = capture_phrase(iter(utterance(PLAIN, 2)), is_speech)
    assert clip is not None


@pytest.mark.parametrize(
    "stream,reason",
    [
        (utterance(HEY, 1), "too short"),
        (utterance(HEY, 33), "too long"),
        (frames(QUIET, 500), "heard nothing"),
    ],
)
def test_says_why_a_try_was_rejected(stream, reason):
    reasons = []
    assert capture_phrase(iter(stream), is_speech, reject=reasons.append) is None
    assert reasons == [reason]


# run_training


def session(background, hey=HEY, plain=PLAIN):
    stream = utterance(hey) * 3 + utterance(hey, 1)  # the fourth try is too short
    stream += utterance(hey) * 5
    stream += utterance(plain) * 8
    stream += background
    stream += utterance(hey) * 3 + utterance(plain) * 3
    return stream + frames(QUIET, 500)


def train(tmp_path, stream):
    said = []
    ok = run_training(FakeMic(stream), is_speech, fake_embed, tmp_path / "v.npz", say=said.append)
    return ok, "\n".join(said), Voiceprint.load(tmp_path / "v.npz")


def test_training_saves_both_phrases(tmp_path):
    ok, said, voiceprint = train(tmp_path, session(frames(TALK, 375)))
    assert ok is True
    assert {phrase: len(v) for phrase, v in voiceprint.templates.items()} == {
        "hey sarah": 8,
        "sarah": 8,
    }
    assert all(0 < t < 1 for t in voiceprint.thresholds.values())
    assert "again" in said
    assert "too short" in said
    assert said.count("recognised") == 6
    assert "not recognised" not in said


def test_training_warns_when_background_sounds_the_same(tmp_path):
    background = (utterance(HEY) + utterance(PLAIN)) * 9
    ok, said, voiceprint = train(tmp_path, session(background[:375] + frames(TALK, 375 - len(background[:375]))))
    assert ok is False
    assert "quieter" in said
    assert set(voiceprint.thresholds) == {"hey sarah", "sarah"}


def test_each_live_try_waits_for_the_speaker_to_finish():
    class EarlyDetector:
        def reset(self):
            pass

        def process(self, frame, speech):
            return "hey sarah" if speech else None  # fires on the first word

    stream = iter(utterance(HEY) + utterance(PLAIN))
    assert _try_live(FakeMic(stream), is_speech, EarlyDetector()) == "hey sarah"
    assert PLAIN in [int(frame[0]) for frame in stream]
    remaining = iter(utterance(HEY) + utterance(PLAIN))
    _try_live(FakeMic(remaining), is_speech, EarlyDetector())
    assert HEY not in [int(frame[0]) for frame in remaining]


# wake_test


class FakeDetector:
    def __init__(self, results):
        self._results = iter(results)
        self.last_scores = {}

    def process(self, frame, speech):
        wake, score = next(self._results)
        self.last_scores = {"hey sarah": score}
        return wake


def listen(results, speech):
    said = []
    stream = [frames(HEY if s else QUIET, 1)[0] for s in speech]
    wake_test(stream, is_speech, FakeDetector(results), {"hey sarah": 0.95}, say=said.append)
    return "\n".join(said)


def test_reports_each_wake_and_the_total():
    said = listen([(None, 0.5), ("hey sarah", 0.97), (None, 0.5)], [True, True, False])
    assert "hey sarah" in said and "0.97" in said
    assert "1 wake" in said


def test_reports_a_near_miss():
    results = [(None, 0.93)] + [(None, 0.2)] * 13
    said = listen(results, [True] + [False] * 13)
    assert "near miss" in said and "0.93" in said and "0.95" in said


def test_stays_quiet_about_unrelated_speech():
    results = [(None, 0.5)] * 14
    assert "near miss" not in listen(results, [True] + [False] * 13)


def test_ctrl_c_still_prints_the_total():
    def stream():
        yield frames(HEY, 1)[0]
        raise KeyboardInterrupt

    said = []
    detector = FakeDetector([("hey sarah", 0.99)])
    wake_test(stream(), is_speech, detector, {"hey sarah": 0.95}, say=said.append)
    assert "1 wake" in said[-1]


# training that holds its result


def test_nothing_is_saved_before_the_check_ends(tmp_path):
    def breaks_during_the_check():
        yield from session(frames(TALK, 375))[: -(len(utterance(HEY)) * 6 + 500)]
        raise OSError("microphone gone")

    with pytest.raises(OSError):
        run_training(FakeMic(breaks_during_the_check()), is_speech, fake_embed, tmp_path / "v.npz", say=lambda m: None)
    assert not (tmp_path / "v.npz").exists()


def test_result_counts_missed_checks(tmp_path):
    stream = session(frames(TALK, 375))[: -(len(utterance(HEY)) * 6 + 500)]
    stream += utterance(HEY) * 3 + utterance(PLAIN) * 2 + utterance(TALK) + frames(QUIET, 500)
    result = train_voiceprint(FakeMic(stream), is_speech, fake_embed, say=lambda m: None)
    assert (result.clear, result.missed, result.good) == (True, 1, False)
    assert set(result.voiceprint.thresholds) == {"hey sarah", "sarah"}


def test_clear_and_recognised_is_good():
    result = train_voiceprint(FakeMic(session(frames(TALK, 375))), is_speech, fake_embed, say=lambda m: None)
    assert (result.missed, result.good) == (0, True)
