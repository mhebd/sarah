import numpy as np
import pytest

from sarah.apps import App
from sarah.config import ConfigError, load_config
from sarah.intent import Refused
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


def test_adding_and_removing_corrections(tmp_path):
    model = make(tmp_path)
    model.add_correction("Hey Sarah, Mix Song.", "Hey Sarah, next song")
    model.add_correction("go to fars workspace", "go to first workspace")
    assert saved(model).corrections == {"mix song": "next song", "go to fars workspace": "go to first workspace"}
    model.add_correction("MIX SONG please", "previous song")  # taught again: replaced
    assert model.corrections() == [
        ("go to fars workspace", "go to first workspace", None), ("mix song", "previous song", None),
    ]
    model.remove_correction("mix song")
    model.remove_correction("go to fars workspace")
    assert saved(model).corrections == {}


def test_teaching_replaces_however_the_old_one_was_written(tmp_path):
    model = make(tmp_path, '[corrections]\n"Mix song." = "pause"\n')
    model.add_correction("mix song", "next song")
    assert saved(model).corrections == {"mix song": "next song"}


@pytest.mark.parametrize(
    "heard,understand,reason",
    [
        ("", "next song", "Type what SARAH hears"),
        ("pause", "next song", "already understands"),
        ("go to claude", "next song", "already understands"),  # an app
        ("go to code", "next song", "already understands"),  # a nickname's app, by part of its name
        ("mix song", "sing", "not a command"),
        ("mix song", "close claude", "never close"),
    ],
)
def test_a_refused_correction_is_not_saved(tmp_path, heard, understand, reason):
    model = make(tmp_path)
    assert reason in model.check_correction(heard, understand)
    with pytest.raises(Refused, match=reason):
        model.add_correction(heard, understand)
    assert not model.user_path.exists()


def test_a_correction_that_may_be_taught_has_nothing_against_it(tmp_path):
    model = make(tmp_path)
    assert model.check_correction("mix song", "next song") is None
    assert not model.user_path.exists()


def test_apps_are_listed_only_when_the_rule_needs_them(tmp_path):
    model = make(tmp_path)
    model._apps = lambda: (_ for _ in ()).throw(AssertionError("not needed"))
    assert model.check_correction("mix song", "next song") is None


def test_a_hand_written_entry_that_is_not_used_says_why(tmp_path):
    model = make(tmp_path, '[corrections]\n"mix song" = "close claude"\n"pause" = "next song"\n')
    listed = model.corrections()
    assert [(heard, meant) for heard, meant, _ in listed] == [("mix song", "close claude"), ("pause", "next song")]
    assert "never close" in listed[0][2] and "already understands" in listed[1][2]


def test_corrections_and_a_damaged_file(tmp_path):
    model = make(tmp_path, "voice = = 1\n")
    with pytest.raises(ConfigError):
        model.add_correction("mix song", "next song")
    assert model.user_path.read_text() == "voice = = 1\n"
