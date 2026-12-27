import stat
from pathlib import Path

import numpy as np
import pytest

from sarah.audio import FRAME
from sarah.wake import (
    Embedder,
    Voiceprint,
    VoiceprintError,
    WakeDetector,
    calibrate_threshold,
    subsequence_distance,
)


def vectors(count, seed):
    raw = np.random.default_rng(seed).normal(size=(count, 96))
    return raw / np.linalg.norm(raw, axis=1, keepdims=True)


TEMPLATE = vectors(8, 1)
NOISE = vectors(20, 2)


def test_phrase_at_the_end_is_found():
    assert subsequence_distance(TEMPLATE, np.vstack([NOISE, TEMPLATE])) < 1e-6


def test_slower_phrase_is_still_found():
    stretched = np.repeat(TEMPLATE, 2, axis=0)
    assert subsequence_distance(TEMPLATE, np.vstack([NOISE, stretched])) < 0.05


def test_unrelated_sound_is_far():
    assert subsequence_distance(TEMPLATE, NOISE) > 0.5


def test_phrase_long_ago_does_not_count():
    assert subsequence_distance(TEMPLATE, np.vstack([TEMPLATE, NOISE])) > 0.5


def test_threshold_between_voice_and_background():
    threshold, ok = calibrate_threshold([0.9] * 8, [0.5, 0.6])
    assert (threshold, ok) == (pytest.approx(0.75), True)


def test_threshold_when_background_is_too_close():
    threshold, ok = calibrate_threshold([0.6] * 8, [0.8])
    assert (threshold, ok) == (pytest.approx(0.81), False)


def print_for(template=TEMPLATE, threshold=0.9):
    return Voiceprint({"hey sarah": [template]}, {"hey sarah": threshold})


def test_save_and_load(tmp_path):
    path = tmp_path / "private" / "voiceprint.npz"
    print_for().save(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    loaded = Voiceprint.load(path)
    assert np.array_equal(loaded.templates["hey sarah"][0], TEMPLATE)
    assert loaded.thresholds == {"hey sarah": 0.9}


@pytest.mark.parametrize("content", [None, b"junk", b""])
def test_unusable_voiceprint(tmp_path, content):
    path = tmp_path / "voiceprint.npz"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(VoiceprintError):
        Voiceprint.load(path)


def detector(phrases=("hey sarah",), live=None, offset=0.0):
    heard = np.vstack([NOISE, TEMPLATE]) if live is None else live
    return WakeDetector(print_for(), lambda audio: heard, list(phrases), offset)


SOUND = np.ones(FRAME, dtype=np.int16)


def test_wakes_on_a_match():
    wake = detector()
    assert wake.process(SOUND, True) == "hey sarah"
    assert wake.last_scores["hey sarah"] == pytest.approx(1.0)


def test_embeds_a_two_second_window():
    lengths = []
    wake = WakeDetector(
        print_for(), lambda audio: lengths.append(len(audio)) or NOISE, ["hey sarah"]
    )
    wake.process(SOUND, True)
    assert lengths == [32000]


def test_no_wake_without_recent_speech():
    wake = detector()
    assert wake.process(SOUND, False) is None


def test_wakes_shortly_after_speech_ends():
    wake = detector(live=NOISE)
    wake.process(SOUND, True)
    wake._embed = lambda audio: np.vstack([NOISE, TEMPLATE])
    assert wake.process(SOUND, False) == "hey sarah"


def test_disabled_phrase_is_ignored():
    assert detector(phrases=("sarah",)).process(SOUND, True) is None


def test_offset_raises_the_bar():
    assert detector(offset=0.2).process(SOUND, True) is None


def test_reset_forgets_recent_speech():
    wake = detector(live=NOISE)
    wake.process(SOUND, True)
    wake._embed = lambda audio: np.vstack([NOISE, TEMPLATE])
    wake.reset()
    assert wake.process(SOUND, False) is None


@pytest.fixture(scope="module")
def embedder():
    package = pytest.importorskip("openwakeword")
    models = Path(package.__file__).parent / "resources" / "models"
    if not (models / "embedding_model.onnx").exists():
        pytest.skip("run `python -m sarah setup` first")
    return Embedder()


@pytest.mark.parametrize("samples", [4000, 12000, 16000, 16001, 16537, 27261, 32000, 32031])
def test_embedder_takes_any_length(embedder, samples):
    audio = np.random.default_rng(0).integers(-500, 500, samples).astype(np.int16)
    features = embedder(audio)
    assert features.ndim == 2
    assert features.shape[0] >= 1
    assert features.shape[1] == 96


def test_voiceprint_save_replaces_atomically(tmp_path, monkeypatch):
    path = tmp_path / "v.npz"
    first = Voiceprint({"sarah": [np.ones((2, 96))]}, {"sarah": 0.5})
    first.save(path)

    def broken(file, **arrays):
        file.write(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(np, "savez", broken)
    with pytest.raises(OSError):
        first.save(path)
    assert Voiceprint.load(path).thresholds == {"sarah": 0.5}
    assert path.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["v.npz"]
