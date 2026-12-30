import hashlib
from dataclasses import replace

import pytest

from sarah.voices import (
    DEFAULT_VOICE,
    VOICES,
    Voice,
    VoiceDownloadError,
    VoiceFile,
    download_voices,
    get_voice,
    is_installed,
)

MODEL, SETTINGS = b"model bytes", b'{"audio": 1}'
TINY = Voice(
    "tiny",
    "Tiny (male, US)",
    VoiceFile("en/t.onnx", len(MODEL), hashlib.sha256(MODEL).hexdigest()),
    VoiceFile("en/t.onnx.json", len(SETTINGS), "git:" + hashlib.sha1(b"blob %d\0" % len(SETTINGS) + SETTINGS).hexdigest()),
)


def fetcher(contents=None):
    calls = []

    def fetch(url, destination):
        calls.append(url)
        destination.write_bytes((contents or {}).get(url.rsplit("/", 1)[1], MODEL if url.endswith("onnx") else SETTINGS))

    return calls, fetch


def test_catalogue_has_five_english_and_four_bangla_voices_in_order():
    assert [voice.key for voice in VOICES] == [
        "joe", "john", "norman", "kristin", "cori", "bangla1", "bangla2", "bangla3", "bangla4",
    ]
    labels = [voice.label for voice in VOICES if voice.language == "en"]
    assert sum("(male" in label for label in labels) == 3
    assert sum("(female" in label for label in labels) == 2


def test_removed_voices_are_gone_and_fall_back_to_john():
    keys = {voice.key for voice in VOICES}
    assert "linda" not in keys and "bryce" not in keys
    assert get_voice("linda").key == "john" == get_voice("bryce").key
    assert len({voice.key for voice in VOICES}) == len(VOICES)
    assert get_voice(DEFAULT_VOICE).key == "john" == get_voice("nobody").key
    for voice in VOICES:
        assert len(voice.model.digest) == 64 and voice.config.digest.startswith("git:")
        assert voice.config.path == voice.model.path + ".json"


def test_download_verifies_and_skips_what_is_already_there(tmp_path):
    calls, fetch = fetcher()
    download_voices(tmp_path, fetch, say=lambda m: None, voices=(TINY,))
    assert is_installed(TINY, tmp_path)
    assert all(url.startswith("https://huggingface.co/rhasspy/piper-voices/resolve/6992629d") for url in calls)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["t.onnx", "t.onnx.json"]
    download_voices(tmp_path, fetch, say=lambda m: None, voices=(TINY,))
    assert len(calls) == 2


@pytest.mark.parametrize("name", ["t.onnx", "t.onnx.json"])
def test_wrong_checksum_is_rejected_and_leaves_no_file(tmp_path, name):
    wrong = {name: b"x" * len(MODEL if name == "t.onnx" else SETTINGS)}  # right size
    with pytest.raises(VoiceDownloadError, match=name):
        download_voices(tmp_path, fetcher(wrong)[1], say=lambda m: None, voices=(TINY,))
    assert not (tmp_path / name).exists() and not list(tmp_path.glob("*.part"))


def test_network_failure_is_a_download_error(tmp_path):
    def fetch(url, destination):
        destination.write_bytes(b"half")
        raise OSError("no network")

    with pytest.raises(VoiceDownloadError, match="no network"):
        download_voices(tmp_path, fetch, say=lambda m: None, voices=(TINY,))
    assert list(tmp_path.iterdir()) == []


def test_half_downloaded_file_is_fetched_again(tmp_path):
    (tmp_path / "t.onnx").write_bytes(MODEL[:3])
    (tmp_path / "t.onnx.json").write_bytes(SETTINGS)
    assert not is_installed(TINY, tmp_path)
    calls, fetch = fetcher()
    download_voices(tmp_path, fetch, say=lambda m: None, voices=(TINY,))
    assert len(calls) == 1 and is_installed(TINY, tmp_path)


def test_four_bangla_voices_share_one_model():
    bangla = [voice for voice in VOICES if voice.language == "bn"]
    assert [voice.speaker for voice in bangla] == [0, 2, 4, 12]
    assert ["(male" in voice.label for voice in bangla] == [True, True, True, False]
    assert len({voice.model for voice in bangla}) == 1 and bangla[0].model.name == "bn_BD-google-medium.onnx"
    assert all(voice.speaker is None for voice in VOICES if voice.language == "en")


def test_a_shared_model_is_downloaded_once(tmp_path):
    calls, fetch = fetcher()
    download_voices(tmp_path, fetch, say=lambda m: None, voices=(TINY, replace(TINY, key="tiny2", speaker=1)))
    assert len(calls) == 2
