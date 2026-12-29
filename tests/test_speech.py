from types import SimpleNamespace

from sarah.speech import Speaker
from sarah.voices import get_voice


def install(folder, key="john"):
    voice = get_voice(key)
    for file in (voice.model, voice.config):
        with (folder / file.name).open("wb") as handle:
            handle.truncate(file.size)  # right size, takes no space
    return folder


class Output:
    def __init__(self, rate):
        self.rate, self.log = rate, []

    def __getattr__(self, name):
        return lambda *args: self.log.append((name, *args))


def rig(tmp_path, chunks, **kwargs):
    outputs, loads = [], []
    voice = SimpleNamespace(synthesize=lambda text: chunks)

    def output(rate):
        outputs.append(Output(rate))
        return outputs[-1]

    def load(path):
        loads.append(path)
        return voice

    speaker = Speaker("john", install(tmp_path), load=load, output=output, **kwargs)
    return speaker, outputs, loads


def chunk(data, rate=22050):
    return SimpleNamespace(sample_rate=rate, audio_int16_bytes=data)


def test_speaker_plays_each_chunk_at_its_sample_rate(tmp_path):
    speaker, outputs, loads = rig(tmp_path, [chunk(b"ab"), chunk(b"cd")])
    assert speaker.say("hello") is True
    assert outputs[0].rate == 22050
    assert outputs[0].log == [("start",), ("write", b"ab"), ("write", b"cd"), ("stop",), ("close",)]
    speaker.say("again")
    assert len(loads) == 1 and loads[0].name == "en_US-john-medium.onnx"


def test_speaker_returns_false_when_the_voice_is_missing(tmp_path):
    speaker = Speaker("john", tmp_path, load=None, output=None)
    assert speaker.load() is False and speaker.say("hello") is False


def test_speaker_returns_false_when_the_voice_breaks(tmp_path):
    def broken(path):
        raise RuntimeError("bad model")

    assert Speaker("john", install(tmp_path), load=broken).say("hello") is False


def test_speaker_closes_the_output_when_playing_fails(tmp_path):
    def chunks():
        yield chunk(b"ab")
        raise RuntimeError("boom")

    speaker, outputs, _ = rig(tmp_path, chunks())
    assert speaker.say("hello") is False
    assert outputs[0].log[-2:] == [("stop",), ("close",)]


def test_no_sound_at_all_counts_as_failure(tmp_path):
    speaker, outputs, _ = rig(tmp_path, [])
    assert speaker.say("hello") is False and outputs == []


def test_a_voice_that_shares_a_model_speaks_as_its_own_speaker(tmp_path):
    asked = []

    def synthesize(text, settings):
        asked.append((text, settings.speaker_id))
        return [chunk(b"ab")]

    install(tmp_path, "bangla4")
    speaker = Speaker("bangla4", tmp_path, load=lambda path: SimpleNamespace(synthesize=synthesize), output=Output)
    assert speaker.say("খুলছি") is True and asked == [("খুলছি", 12)]
