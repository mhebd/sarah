import numpy as np
import pytest

from sarah.audio import FRAME, MicrophoneError
from sarah.enroll import TrainingResult
from sarah.service import ServiceError, Status, listening_lock
from sarah.trainer import Retraining
from sarah.wake import Voiceprint


def voiceprint(threshold):
    return Voiceprint({"sarah": [np.ones((2, 96))]}, {"sarah": threshold})


class Service:
    def __init__(self, running=True):
        self.running, self.calls = running, []

    def status(self):
        return Status(True, self.running, True, False, self.running)

    def set_listening(self, on):
        self.calls.append(on)
        self.running = on


class Mic:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def frames(self):
        while True:
            yield np.zeros(FRAME, dtype=np.int16)

    def flush(self):
        pass


def training(clear=True, missed=0, before_end=lambda mic: None):
    def train(mic, is_speech, embed, say=print):
        say("Say 'Hey Sarah'")
        next(mic.frames())
        before_end(mic)
        return TrainingResult(voiceprint(0.9), clear, missed)

    return train


@pytest.fixture
def rig(tmp_path):
    out = tmp_path / "v.npz"
    voiceprint(0.5).save(out)

    def make(train, service=None, microphone=Mic):
        service = service or Service()
        made = Retraining(out, tmp_path / "lock", service=service, microphone=microphone,
                          tools=lambda: (None, None), train=train)
        return made, service

    make.saved = lambda: Voiceprint.load(out).thresholds["sarah"]
    make.lock = tmp_path / "lock"
    make.out = out
    return make


def test_good_result_is_saved_and_listening_resumes(rig):
    retraining, service = rig(training())
    said = []
    assert retraining.run(said.append) == "saved"
    assert said == ["Say 'Hey Sarah'"]
    assert rig.saved() == 0.9 and service.calls == [False, True]


def test_the_service_is_stopped_while_training(rig):
    states = []
    service = Service()
    retraining, _ = rig(training(before_end=lambda mic: states.append(service.running)), service)
    retraining.run(print)
    assert states == [False]


@pytest.mark.parametrize("clear,missed", [(False, 0), (True, 1)])
def test_poor_result_waits_for_the_choice(rig, clear, missed):
    retraining, service = rig(training(clear, missed))
    assert retraining.run(print) == "poor"
    assert (retraining.result.clear, retraining.result.missed) == (clear, missed)
    assert rig.saved() == 0.5 and service.calls == [False] and retraining.has_old


@pytest.mark.parametrize("keep,saved", [(True, 0.9), (False, 0.5)])
def test_finish_keeps_or_discards_and_restarts(rig, keep, saved):
    retraining, service = rig(training(clear=False))
    retraining.run(print)
    retraining.finish(keep)
    assert rig.saved() == saved and service.calls == [False, True]
    retraining.finish(True)  # nothing held any more
    assert rig.saved() == saved and service.calls == [False, True]


def test_cancel_keeps_the_old_file_and_restarts(rig):
    holder = []
    retraining, service = rig(training(before_end=lambda mic: (holder[0].cancel(), next(mic.frames()))))
    holder.append(retraining)
    assert retraining.run(print) == "cancelled"
    assert rig.saved() == 0.5 and service.calls == [False, True]


def test_cancel_after_the_last_frame_still_cancels(rig):
    holder = []
    retraining, service = rig(training(before_end=lambda mic: holder[0].cancel()))
    holder.append(retraining)
    assert retraining.run(print) == "cancelled"
    assert rig.saved() == 0.5
    assert retraining.run(print) == "cancelled"  # it cancels again itself, not a stale flag


def test_a_cancel_is_used_up_by_one_run(rig):
    retraining, service = rig(training())
    retraining.cancel()
    assert retraining.run(print) == "cancelled"
    assert retraining.run(print) == "saved"


def test_microphone_failure_keeps_the_old_file_and_restarts(rig):
    class Broken(Mic):
        def __enter__(self):
            raise MicrophoneError("cannot open the microphone")

    retraining, service = rig(training(), microphone=Broken)
    assert retraining.run(print) == "failed"
    assert "microphone" in retraining.error
    assert rig.saved() == 0.5 and service.calls == [False, True]


def test_train_again_still_restarts_a_service_that_was_running(rig):
    retraining, service = rig(training(clear=False))
    retraining.run(print)
    retraining.run(print)
    retraining.finish(False)
    assert service.calls == [False, True] and service.running


def test_a_stopped_service_stays_stopped(rig):
    retraining, service = rig(training(), Service(running=False))
    retraining.run(print)
    assert service.calls == []


def test_another_listening_sarah_blocks_retraining(rig):
    retraining, service = rig(training(), Service(running=False))
    with listening_lock(rig.lock):
        assert retraining.run(print) == "failed"
    assert "Another SARAH" in retraining.error and rig.saved() == 0.5


def test_no_old_training(rig):
    rig.out.unlink()
    retraining, _ = rig(training(clear=False))
    retraining.run(print)
    assert not retraining.has_old


def test_a_service_that_will_not_restart_is_reported(rig):
    class Stuck(Service):
        def set_listening(self, on):
            if on:
                raise ServiceError("could not start")
            super().set_listening(on)

    retraining, _ = rig(training(), Stuck())
    assert retraining.run(print) == "saved"
    assert "could not start" in retraining.error
