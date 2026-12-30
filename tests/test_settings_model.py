import numpy as np
import pytest

from sarah.apps import App
from sarah.config import ConfigError, load_config
from sarah.intent import Refused
from sarah.settings_model import Debouncer, SettingsModel, offset_for, position_for
from sarah.tasks import RADIOS, TASKS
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


SITE = '[websites]\n"YouTube" = "https://www.youtube.com"\n'


def with_defaults(tmp_path, user=None):
    model = make(tmp_path, user)
    model.defaults_path.write_text(model.defaults_path.read_text() + SITE)
    return model


def test_adding_and_removing_websites_keeps_those_from_the_start(tmp_path):
    model = with_defaults(tmp_path)
    model.add_website("  My   Blog ", "blog.example/a?b=1")
    assert saved(model).websites == {"YouTube": "https://www.youtube.com", "My Blog": "https://blog.example/a?b=1"}
    model.add_website("you tube", "youtube.com")  # said alike: replaced
    assert saved(model).websites == {"My Blog": "https://blog.example/a?b=1", "you tube": "https://youtube.com"}
    model.remove_website("you tube")
    model.remove_website("My Blog")
    model.remove_website("gone already")
    assert saved(model).websites == {}  # and those from the start stay removed


@pytest.mark.parametrize(
    "name, address, reason",
    [("", "a.example", "Type what you say"), ("Blog", "ftp://a.example", "http"), ("Blog", "", "Type the address")],
)
def test_a_refused_website_is_not_saved(tmp_path, name, address, reason):
    model = make(tmp_path)
    assert reason in model.check_website(name, address)
    with pytest.raises(Refused, match=reason):
        model.add_website(name, address)
    assert not model.user_path.exists()


def test_websites_are_listed_with_why_one_is_not_used(tmp_path):
    model = make(tmp_path, '[websites]\nzeta = "z.example"\n"Alpha" = "file:///etc"\n')
    assert model.check_website("Blog", "blog.example") is None
    listed = model.websites()
    assert [(name, address) for name, address, _ in listed] == [("Alpha", "file:///etc"), ("zeta", "z.example")]
    assert "http" in listed[0][2] and listed[1][2] is None


def test_adding_editing_and_removing_routines(tmp_path):
    model = make(tmp_path)
    model.save_routine("Hey Sarah, Start Work.", ["volume 30", "", " open code "])
    model.save_routine("good night", ["pause"])
    assert saved(model).routines == {"start work": ["volume 30", "open code"], "good night": ["pause"]}
    model.save_routine("start work", ["mute"], replaces="start work")
    assert saved(model).routines == {"good night": ["pause"], "start work": ["mute"]}
    model.save_routine("bed time", ["pause"], replaces="good night")  # renamed
    assert saved(model).routines == {"start work": ["mute"], "bed time": ["pause"]}
    assert [name for name, *_ in model.routines()] == ["bed time", "start work"]
    model.remove_routine("start work")
    model.remove_routine("bed time")
    assert saved(model).routines == {}


@pytest.mark.parametrize(
    "said, steps, reason",
    [("mute", ["pause"], "already does something"), ("go", ["sing"], "Line 1"), ("go", [], "at least one"),
     ("start work", ["pause"], "already a routine")],
)
def test_a_refused_routine_is_not_saved(tmp_path, said, steps, reason):
    model = make(tmp_path, '[routines]\n"start work" = ["mute"]\n')
    assert reason in str(model.check_routine(said, steps))
    with pytest.raises(Refused, match=reason):
        model.save_routine(said, steps)
    assert saved(model).routines == {"start work": ["mute"]}


def test_a_routine_that_may_be_saved_has_nothing_against_it(tmp_path):
    model = make(tmp_path, '[routines]\n"start work" = ["mute"]\n')
    assert model.check_routine("good night", ["pause"]) is None
    assert model.check_routine("start work", ["pause"], replaces="start work") is None
    assert model.check_routine("go", ["pause", "sing"]).line == 2


def test_routines_are_listed_with_what_is_wrong_with_them(tmp_path):
    model = make(tmp_path, '[routines]\n"mute" = ["pause"]\n"b work" = ["open code", "open gone"]\n"c" = ["mute"]\n')
    listed = model.routines()
    assert [(name, steps) for name, steps, _, _ in listed] == [
        ("b work", ["open code", "open gone"]), ("c", ["mute"]), ("mute", ["pause"]),
    ]
    assert listed[0][2] is None and listed[0][3] == ["Line 2, “open gone”: there is no app, folder or website called “gone”."]
    assert listed[1][2:] == (None, [])
    assert "already does something" in listed[2][2] and listed[2][3] == []


def test_the_apps_are_listed_once_to_check_a_routine(tmp_path):
    model = make(tmp_path)
    calls = []
    model._apps = lambda: calls.append(1) or APPS
    assert model.check_routine("start work", ["open code", "close claude", "open claude"]) is None
    assert len(calls) == 1


def test_a_correction_may_lead_to_a_routine_but_not_one_that_closes(tmp_path):
    model = make(tmp_path, '[routines]\n"good night" = ["pause"]\n"tidy up" = ["close claude"]\n')
    assert model.check_correction("good knight", "good night") is None
    model.add_correction("Good knight.", "Sarah, good night")
    assert saved(model).corrections == {"good knight": "good night"}
    assert model.corrections() == [("good knight", "good night", None)]
    assert "never close" in model.check_correction("tidy cup", "tidy up")
    assert "already understands" in model.check_correction("good night", "next song")
    assert "already understands" in model.check_correction("tidy up", "good night")


@pytest.mark.parametrize("edit", [
    lambda model: model.add_website("a", "a.example"),
    lambda model: model.remove_website("a"),
    lambda model: model.save_routine("go", ["mute"]),
    lambda model: model.remove_routine("go"),
])
def test_websites_and_routines_leave_a_damaged_file_alone(tmp_path, edit):
    model = make(tmp_path, "voice = = 1\n")
    with pytest.raises(ConfigError):
        edit(model)
    assert model.user_path.read_text() == "voice = = 1\n"


def test_wifi_and_bluetooth_is_its_own_switch_after_the_screen_one():
    keys = [task.key for task in TASKS]
    assert keys[keys.index("desktop") + 1] == "radios"
    assert (RADIOS.label, RADIOS.off_reply) == ("Wi-Fi and Bluetooth", "Wi-Fi and Bluetooth is turned off")
