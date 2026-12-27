import numpy as np
import pytest

from sarah.apps import App
from sarah.config import load_config
from sarah.settings_model import Debouncer, SettingsModel, offset_for, position_for
from sarah.wake import Voiceprint

CODE = App("code.desktop", "Visual Studio Code")
APPS = [CODE, App("claude.desktop", "Claude")]


def make(tmp_path, user=None):
    defaults = tmp_path / "defaults.toml"
    defaults.write_text('threshold_offset = -0.02\n[aliases]\n"vs code" = "code.desktop"\n')
    user_path = tmp_path / "user.toml"
    if user is not None:
        user_path.write_text(user)
    return SettingsModel(defaults, user_path, tmp_path / "v.npz", apps=lambda: APPS)


def saved(model):
    return load_config(model.defaults_path, model.user_path)


def test_sensitivity_maps_to_the_offset():
    assert (offset_for(0), offset_for(1), offset_for(0.625)) == (0.03, -0.05, -0.02)
    assert position_for(-0.02) == 0.625
    assert (position_for(0.5), position_for(-0.5)) == (0.0, 1.0)


def test_saves_settings_and_task_switches(tmp_path):
    model = make(tmp_path)
    model.set("voice_name", "cori")
    model.set_task("open_apps", False)
    config = saved(model)
    assert (config.voice_name, config.tasks, config.threshold_offset) == ("cori", {"open_apps": False}, -0.02)


def test_first_nickname_edit_keeps_the_default_nicknames(tmp_path):
    model = make(tmp_path)
    assert model.add_alias("  My   Claude ", "claude.desktop")
    assert saved(model).aliases == {"vs code": "code.desktop", "my claude": "claude.desktop"}
    model.remove_alias("vs code")
    model.remove_alias("my claude")
    assert saved(model).aliases == {}  # and the defaults stay removed


@pytest.mark.parametrize("spoken,app_id", [("", "claude.desktop"), ("   ", "claude.desktop"), ("x", "")])
def test_blank_nickname_is_refused(tmp_path, spoken, app_id):
    model = make(tmp_path)
    assert not model.add_alias(spoken, app_id)
    assert not model.user_path.exists()


def test_nickname_for_a_removed_app_has_no_name(tmp_path):
    model = make(tmp_path, '[aliases]\nb = "gone.desktop"\na = "code.desktop"\n')
    assert model.nicknames() == [("a", "code.desktop", "Visual Studio Code"), ("b", "gone.desktop", None)]
    assert model.app_choices() == [APPS[1], CODE]


def test_damaged_file_is_reported_and_reset_keeps_a_copy(tmp_path):
    model = make(tmp_path, "voice = = 1\n")
    assert model.config() is None and "user.toml" in model.error
    assert model.problem() == model.error
    model.reset()
    assert model.config() is not None and model.error is None
    assert (tmp_path / "user.toml.bak").read_text() == "voice = = 1\n"


def test_problem_says_when_there_is_no_voice_training(tmp_path):
    model = make(tmp_path)
    assert "Retrain my voice" in model.problem()
    Voiceprint({"sarah": [np.ones((2, 96))]}, {"sarah": 0.5}).save(tmp_path / "v.npz")
    assert model.problem() is None


class Clock:
    def __init__(self):
        self.pending, self.count = {}, 0

    def schedule(self, delay, function):
        self.count += 1
        self.pending[self.count] = (delay, function)
        return self.count

    def unschedule(self, handle):
        del self.pending[handle]

    def run(self):
        for handle, (_, function) in list(self.pending.items()):
            del self.pending[handle]
            function()


def test_debouncer_runs_only_the_last_call():
    clock, ran = Clock(), []
    debouncer = Debouncer(1000, clock.schedule, clock.unschedule)
    for number in range(20):
        debouncer.call(lambda n=number: ran.append(n))
    assert [delay for delay, _ in clock.pending.values()] == [1000]
    clock.run()
    assert ran == [19]


def test_debouncer_flush_runs_now_and_cancel_drops():
    clock, ran = Clock(), []
    debouncer = Debouncer(1000, clock.schedule, clock.unschedule)
    debouncer.call(lambda: ran.append("flushed"))
    debouncer.flush()
    debouncer.flush()  # nothing left
    debouncer.call(lambda: ran.append("dropped"))
    debouncer.cancel()
    clock.run()
    assert ran == ["flushed"] and clock.pending == {}


def test_nickname_of_only_dropped_words_is_refused(tmp_path):
    assert not make(tmp_path).add_alias("please", "claude.desktop")
