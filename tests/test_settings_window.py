"""The window with fakes behind it. It is built but never shown."""

import gi
import numpy as np
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

import sarah.settings_window as sw

from sarah.apps import App
from sarah.config import load_config
from sarah.enroll import TrainingResult
from sarah.examples import GROUPS
from sarah.service import ServiceError, Status
from sarah.settings_model import SettingsModel
from sarah.settings_window import build_window
from sarah.voices import VOICES
from sarah.wake import Voiceprint
from sarah.windows import WindowsUnavailable

if not Gtk.init_check():
    pytest.skip("no display", allow_module_level=True)
Adw.init()


class Service:
    ServiceError = ServiceError

    def __init__(self, running=True, at_login=True):
        self.running, self.at_login, self.calls, self.broken = running, at_login, [], False

    def status(self):
        return Status(True, self.running, self.at_login, False, self.running)

    def restart(self):
        self.calls.append("restart")

    def set_listening(self, on):
        self.calls.append(("listening", on))
        if self.broken:
            raise ServiceError("Unit is masked & <broken>")
        self.running = on

    def set_at_login(self, on):
        self.calls.append(("login", on))
        self.at_login = on


class Retraining:
    def __init__(self, outcome="saved", result=None):
        self.outcome, self.result, self.log, self.error, self.has_old = outcome, result, [], "", True

    def run(self, say):
        say("Say 'Hey Sarah'  (1/8)")
        self.log.append("run")
        return self.outcome

    def cancel(self):
        self.log.append("cancel")

    def finish(self, keep):
        self.log.append(("finish", keep))


class Speaker:
    spoken: list = []
    available = True

    def __init__(self, key):
        self.key = key

    def load(self):
        return self.available

    def say(self, text):
        self.spoken.append((self.key, text))
        return True


class Rig:
    def __init__(self, tmp_path, user=None, service=None, retraining=None, voice=True, background=None):
        defaults = tmp_path / "defaults.toml"
        defaults.write_text('allow_plain_sarah = true\nthreshold_offset = -0.02\n[aliases]\n"vs code" = "code.desktop"\n')
        user_path = tmp_path / "user.toml"
        if user is not None:
            user_path.write_text(user)
        if voice:
            Voiceprint({"sarah": [np.ones((2, 96))]}, {"sarah": 0.5}).save(tmp_path / "v.npz")
        self.model = SettingsModel(defaults, user_path, tmp_path / "v.npz", apps=lambda: [App("code.desktop", "Code & <Co>")])
        self.service = service or Service()
        self.retraining = retraining or Retraining()
        self.timers = []
        Speaker.spoken, Speaker.available = [], True
        self.window = build_window(
            None, self.model, self.service, self.retraining, Speaker,
            background=background or self.now,
            schedule=lambda delay, function: self.timers.append(function) or len(self.timers) - 1,
            unschedule=lambda handle: self.timers.__setitem__(handle, None),
        )

    @staticmethod
    def now(work, done):
        try:
            value, error = work(), None
        except Exception as raised:
            value, error = None, raised
        done(value, error)

    def wait(self):
        """Let the debounce time pass."""
        timers, self.timers[:] = list(self.timers), [None] * len(self.timers)
        for function in timers:
            if function:
                function()

    def saved(self):
        return load_config(self.model.defaults_path, self.model.user_path)


def test_controls_show_the_saved_settings(tmp_path):
    rig = Rig(
        tmp_path,
        'voice = false\nvoice_name = "cori"\nallow_plain_sarah = false\nthreshold_offset = -0.05\n'
        "[tasks]\nopen_apps = false\n",
        Service(running=False, at_login=True),
    )
    window = rig.window
    assert (window.listening.get_active(), window.at_login.get_active()) == (False, True)
    assert window.speak.get_active() is False and window.plain.get_active() is False
    assert VOICES[window.voice.get_selected()].key == "cori"
    assert window.sensitivity.get_value() == 1.0
    assert window.tasks["open_apps"].get_active() is False
    assert [row.get_title() for row in window.nickname_rows] == ["vs code"]
    assert window.nickname_rows[0].get_subtitle() == "Code & <Co>"
    rig.wait()
    assert rig.service.calls == []  # showing them changes nothing
    assert not rig.model.user_path.read_text().startswith("# Written")


def test_a_change_is_saved_and_restarts_a_running_service_once(tmp_path):
    rig = Rig(tmp_path)
    for position in (0.1, 0.4, 0.9, 1.0):
        rig.window.sensitivity.set_value(position)
    rig.window.voice.set_selected([v.key for v in VOICES].index("joe"))
    rig.window.speak.set_active(False)
    rig.window.plain.set_active(False)
    rig.window.tasks["open_apps"].set_active(False)
    config = rig.saved()
    assert (config.voice_name, config.voice, config.allow_plain_sarah, config.threshold_offset) == ("joe", False, False, -0.05)
    assert config.tasks == {"open_apps": False}
    assert rig.service.calls == []
    rig.wait()
    assert rig.service.calls == ["restart"]


def test_a_stopped_service_is_not_started_by_a_change(tmp_path):
    rig = Rig(tmp_path, service=Service(running=False))
    rig.window.speak.set_active(False)
    rig.wait()
    assert rig.service.calls == []


def test_closing_applies_a_waiting_change(tmp_path):
    rig = Rig(tmp_path)
    rig.window.speak.set_active(False)
    rig.window.close_window()
    assert rig.service.calls == ["restart"]


def test_switches_drive_the_service(tmp_path):
    rig = Rig(tmp_path)
    rig.window.listening.set_active(False)
    rig.window.at_login.set_active(False)
    assert rig.service.calls == [("listening", False), ("login", False)]
    assert rig.window.general.get_description() == "SARAH is off"


def test_failed_switch_returns_to_the_real_state_and_shows_why(tmp_path):
    service = Service()
    service.broken = True
    rig = Rig(tmp_path, service=service)
    rig.window.listening.set_active(False)
    assert rig.window.listening.get_active() is True
    assert "masked" in rig.window.last_message
    assert service.calls == [("listening", False)]  # putting it back did not call again


def test_window_says_why_sarah_cannot_start(tmp_path):
    rig = Rig(tmp_path, voice=False)
    assert rig.window.banner.get_revealed()
    assert "voice training" in rig.window.banner.get_title()


def test_damaged_file_disables_controls_and_offers_reset(tmp_path):
    rig = Rig(tmp_path, "voice = = 1\n")
    window = rig.window
    assert "user.toml" in window.banner.get_title()
    assert window.banner.get_button_label() == "Reset to defaults"
    assert not window.voice.is_sensitive() and not window.tasks["open_apps"].is_sensitive()
    assert window.listening.is_sensitive()
    window.reset()
    assert window.voice.is_sensitive() and not window.banner.get_revealed()


def test_removed_voice_in_the_file_shows_john_and_is_not_rewritten(tmp_path):
    rig = Rig(tmp_path, 'voice_name = "linda"\n')
    window = rig.window
    assert VOICES[window.voice.get_selected()].key == "john"
    assert not window.banner.get_revealed()
    rig.wait()
    assert (tmp_path / "user.toml").read_text() == 'voice_name = "linda"\n'


def test_test_button_speaks_with_the_chosen_voice(tmp_path):
    rig = Rig(tmp_path, 'voice_name = "kristin"\n')
    rig.window.test_voice()
    assert Speaker.spoken == [("kristin", "Hello, this is how I will sound.")]
    rig.window.voice.set_selected([v.key for v in VOICES].index("bangla1"))
    rig.window.test_voice()
    assert Speaker.spoken.pop() == ("bangla1", "হ্যালো, আমার কণ্ঠ এমন শোনাবে।")
    Speaker.available = False
    rig.window.test_voice()
    assert "python -m sarah setup" in rig.window.last_message and len(Speaker.spoken) == 1


def test_adding_and_removing_nicknames(tmp_path):
    rig = Rig(tmp_path)
    rig.window.add_nickname("editor", "code.desktop")
    assert [row.get_title() for row in rig.window.nickname_rows] == ["editor", "vs code"]
    rig.window.remove_nickname("vs code")
    assert rig.saved().aliases == {"editor": "code.desktop"}
    rig.window.add_nickname("  ", "code.desktop")
    assert "Type what you say" in rig.window.last_message


def test_good_retraining_is_reported(tmp_path):
    rig = Rig(tmp_path)
    rig.window.start_retraining()
    assert rig.retraining.log == ["run"]
    assert rig.window.training_lines == ["Say 'Hey Sarah'  (1/8)"]
    assert "saved" in rig.window.last_message


@pytest.mark.parametrize("has_old,choices", [(True, ["new", "old", "again"]), (False, ["new", "again"])])
def test_poor_retraining_offers_a_choice(tmp_path, has_old, choices):
    retraining = Retraining("poor", TrainingResult(None, clear=False, missed=2))
    retraining.has_old = has_old
    rig = Rig(tmp_path, retraining=retraining)
    rig.window.start_retraining()
    dialog = rig.window.choice_dialog
    assert [key for key in ("new", "old", "again") if dialog.has_response(key)] == choices
    assert "2 of 6" in dialog.get_body() and "background" in dialog.get_body()


@pytest.mark.parametrize("response,log", [
    ("new", [("finish", True)]), ("old", [("finish", False)]), ("discard", [("finish", False)]), ("again", ["run"]),
])
def test_the_choice_is_carried_out(tmp_path, response, log):
    rig = Rig(tmp_path, retraining=Retraining("poor", TrainingResult(None, True, 1)))
    rig.window.start_retraining()
    rig.retraining.log.clear()
    rig.window.choose(response)
    assert rig.retraining.log == log


def test_closing_during_retraining_cancels_it(tmp_path):
    held = []
    rig = Rig(tmp_path, background=lambda work, done: held.append((work, done)))
    held.clear()  # the first status look
    rig.window.start_retraining()
    assert not rig.window.speak.is_sensitive() and not rig.window.listening.is_sensitive()
    rig.window.close_window()
    assert rig.retraining.log == ["cancel"]
    for work, done in held:
        rig.now(work, done)
    assert rig.retraining.log == ["cancel", "run", ("finish", False)]


def test_no_restart_while_retraining(tmp_path):
    held = []
    rig = Rig(tmp_path, background=lambda work, done: held.append((work, done)))
    for work, done in held:
        rig.now(work, done)
    held.clear()
    rig.window.speak.set_active(False)
    rig.window.start_retraining()
    rig.wait()
    for work, done in list(held):
        rig.now(work, done)
    assert "restart" not in rig.service.calls


def test_scrolling_over_the_slider_does_not_change_sensitivity(tmp_path):
    controllers = Rig(tmp_path).window.sensitivity.observe_controllers()
    scrolls = [
        c for c in (controllers.get_item(i) for i in range(controllers.get_n_items()))
        if isinstance(c, Gtk.EventControllerScroll)
    ]
    assert scrolls  # the slider has one, and it must not act
    assert all(c.get_propagation_phase() == Gtk.PropagationPhase.NONE for c in scrolls)


def test_hiding_the_mic_icon_is_off_until_switched_on(tmp_path):
    rig = Rig(tmp_path)
    assert rig.window.hide_mic.get_active() is False
    rig.window.hide_mic.set_active(True)
    assert rig.saved().hide_mic_icon is True
    rig.wait()
    assert rig.service.calls == ["restart"]


def test_opening_popup_switch(tmp_path):
    rig = Rig(tmp_path)
    assert rig.window.popup_on_open.get_active() is True
    rig.window.popup_on_open.set_active(False)
    assert rig.saved().popup_on_open is False
    rig.wait()
    assert rig.service.calls == ["restart"]


def descendants(widget):
    child = widget.get_first_child()
    while child:
        yield child
        yield from descendants(child)
        child = child.get_next_sibling()


def test_the_commands_button_is_in_the_header_bar(tmp_path):
    window = Rig(tmp_path).window
    header = next(w for w in descendants(window) if isinstance(w, Adw.HeaderBar))
    assert window.commands_button in descendants(header)
    assert window.commands_button.get_label() == "Commands"


def test_the_commands_button_lists_every_example(tmp_path):
    window = Rig(tmp_path).window
    window.commands_button.emit("clicked")
    listed = [(row.get_title(), row.get_subtitle()) for row in window.command_rows]
    assert listed == [row for _, rows in GROUPS for row in rows]
    assert all(row.get_focusable() and not row.get_use_markup() for row in window.command_rows)
    dialog = window.commands_dialog
    assert dialog.get_title() == "Commands" and dialog.get_can_close()  # so Escape closes it
    scroller = next(w for w in descendants(dialog.get_child()) if isinstance(w, Gtk.ScrolledWindow))
    assert window.command_rows[-1] in descendants(scroller)


def test_commands_can_be_read_with_the_settings_disabled(tmp_path):
    window = Rig(tmp_path, "voise = true\n").window  # a damaged file
    assert not window.speak.is_sensitive() and window.commands_button.is_sensitive()
    window.show_commands()
    assert len(window.command_rows) > 30


def test_reading_commands_leaves_a_retraining_alone(tmp_path):
    held = []
    rig = Rig(tmp_path, background=lambda work, done: held.append((work, done)))
    rig.window.start_retraining()
    training = rig.window._training_dialog
    assert rig.window.commands_button.is_sensitive()
    rig.window.show_commands()
    rig.window.commands_dialog.force_close()
    assert rig.retraining.log == [] and rig.window._training_dialog is training
    assert not rig.window.speak.is_sensitive() and rig.window._training


def group_of(widget):
    while not isinstance(widget, Adw.PreferencesGroup):
        widget = widget.get_parent()
    return widget


def test_corrections_are_listed_added_and_removed(tmp_path):
    rig = Rig(tmp_path, '[corrections]\n"a <b> & c" = "pause"\n"pause" = "next song"\n')
    window = rig.window
    rows = window.correction_rows
    assert [row.get_title() for row in rows] == ["a <b> & c", "pause"]
    assert rows[0].get_subtitle() == "Understood as “pause”"
    assert rows[1].get_subtitle() == "Not used: SARAH already understands that."
    assert all(not row.get_use_markup() and row.get_title_lines() == 0 for row in rows)
    group = group_of(rows[0])
    assert group.get_title() == "Corrections" and "nickname" in group.get_description()
    window.add_correction("Hey Sarah, mix song.", "next song")
    assert [row.get_title() for row in window.correction_rows] == ["a <b> & c", "mix song", "pause"]
    window.remove_correction("pause")
    assert rig.saved().corrections == {"a <b> & c": "pause", "mix song": "next song"}
    rig.wait()
    assert rig.service.calls == ["restart"]


def test_a_refused_correction_says_why_and_restarts_nothing(tmp_path):
    rig = Rig(tmp_path)
    rig.window.add_correction("mix song", "close code")
    assert "never close" in rig.window.last_message
    rig.wait()
    assert rig.service.calls == [] and rig.saved().corrections == {}


def test_corrections_are_disabled_while_the_file_is_damaged(tmp_path):
    window = Rig(tmp_path, "voice = = 1\n").window
    assert not window._correction_group.is_sensitive()


def test_the_add_dialog_checks_as_you_type(tmp_path):
    rig = Rig(tmp_path)
    window = rig.window
    dialog = window.ask_correction()
    heard, meant = window.correction_fields
    assert (heard.get_title(), meant.get_title()) == ("When SARAH hears", "Understand")
    assert heard.get_activates_default() and meant.get_activates_default()
    assert dialog.get_default_response() == "add"
    example = meant.get_ancestor(Adw.PreferencesGroup).get_description()
    assert "“next song”" in example and "Hey Sarah" in example
    assert not dialog.get_response_enabled("add")
    heard.set_text("mix song")
    assert not dialog.get_response_enabled("add") and window.correction_note.get_label() == ""
    meant.set_text("close <code>")
    assert not dialog.get_response_enabled("add") and "never close" in window.correction_note.get_label()
    meant.set_text("sing <b>")
    assert "“sing b” is not a command" in window.correction_note.get_label()
    assert not window.correction_note.get_use_markup() and window.correction_note.get_wrap()
    meant.set_text("next song")
    assert dialog.get_response_enabled("add") and window.correction_note.get_label() == ""
    assert not rig.model.user_path.exists()  # nothing is saved before Add
    dialog.emit("response", "add")
    assert rig.saved().corrections == {"mix song": "next song"}


def test_cancelling_the_add_dialog_saves_nothing(tmp_path):
    rig = Rig(tmp_path)
    dialog = rig.window.ask_correction("mix song")
    rig.window.correction_fields[1].set_text("next song")
    dialog.emit("response", "cancel")
    assert not rig.model.user_path.exists()


def test_the_add_button_opens_an_empty_dialog(tmp_path):
    window = Rig(tmp_path).window
    header = next(w for w in descendants(window._correction_group) if isinstance(w, Gtk.Button) and w.get_label() == "Add")
    header.emit("clicked")
    assert [field.get_text() for field in window.correction_fields] == ["", ""]


def test_teaching_opens_the_dialog_with_what_was_heard(tmp_path):
    rig = Rig(tmp_path)
    rig.window.teach("Hey Sarah, mix song.")
    assert [field.get_text() for field in rig.window.correction_fields] == ["mix song", ""]
    assert not rig.model.user_path.exists()


def test_teaching_takes_a_limited_length(tmp_path):
    window = Rig(tmp_path).window
    window.teach("x" * 5000)
    assert window.correction_fields[0].get_text() == "x" * 200


@pytest.mark.parametrize("state", ["another dialog", "retraining", "damaged file"])
def test_teaching_disturbs_nothing(tmp_path, state):
    held = []
    rig = Rig(
        tmp_path, "voice = = 1\n" if state == "damaged file" else None,
        background=lambda work, done: held.append((work, done)),
    )
    if state == "retraining":
        rig.window.start_retraining()
    if state == "another dialog":
        rig.window.get_visible_dialog = lambda: object()
    training = rig.window._training_dialog
    rig.window.teach("mix song")
    assert rig.window.correction_fields is None
    assert rig.window._training_dialog is training and rig.retraining.log == []


class Line:
    def __init__(self, **options):
        self.options = GLib.VariantDict.new(None)
        for name, value in options.items():
            self.options.insert_value(name, GLib.Variant("s", value))

    def get_options_dict(self):
        return self.options


def test_a_first_and_a_second_start_reach_one_window(monkeypatch, tmp_path):
    seen = []

    class Window:
        def present(self):
            seen.append("present")

        def teach(self, heard):
            seen.append(("teach", heard))

        def come_forward(self):
            seen.append("forward")

        def poll(self):
            return False

    class Application:
        def __init__(self, **options):
            seen.append(("flags", options["flags"]))
            self.handlers, self.window = {}, None

        def add_main_option(self, name, *rest):
            seen.append(("option", name))

        def connect(self, signal, handler):
            self.handlers[signal] = handler

        def get_active_window(self):
            return self.window

        def run(self, argv):
            seen.append(("argv", argv[1:]))
            self.handlers["command-line"](self, Line(teach="mix song"))
            self.handlers["command-line"](self, Line())  # a second launch, from the menu
            self.handlers["command-line"](self, Line(teach="--a <b>"))
            return 0

    def build(app, *args):
        seen.append("built")
        app.window = Window()
        return app.window

    monkeypatch.setattr(sw.Adw, "Application", Application)
    monkeypatch.setattr(sw, "build_window", build)
    monkeypatch.setattr(sw, "Retraining", lambda *a: None)
    monkeypatch.setattr(sw.GLib, "timeout_add_seconds", lambda *a: 0)
    assert sw.run_window(tmp_path / "d", tmp_path / "u", tmp_path / "v", "mix song") == 0
    assert seen == [
        ("flags", Gio.ApplicationFlags.HANDLES_COMMAND_LINE), ("option", "teach"), ("argv", ["--teach=mix song"]),
        "built", "present", ("teach", "mix song"),  # a new window gets the focus by itself
        "present", "present", "forward", ("teach", "--a <b>"),
    ]
    seen.clear()
    assert sw.run_window(tmp_path / "d", tmp_path / "u", tmp_path / "v") == 0
    assert ("argv", []) in seen


@pytest.mark.parametrize("extension", [True, False])
def test_an_open_window_is_brought_forward_by_sarahs_extension(tmp_path, monkeypatch, extension):
    """GNOME only says "is ready" when a window asks for the focus from the background."""
    calls = []

    class Placer:
        def switch(self, app_id, name):
            calls.append((app_id, name))
            if not extension:
                raise WindowsUnavailable("no extension")

    monkeypatch.setattr(sw, "Placer", Placer)
    window = Rig(tmp_path).window
    said = window.last_message
    window.come_forward()
    assert calls == [("org.sarah.Settings.desktop", "SARAH Settings")] and window.last_message == said


LISTS = (
    '[websites]\n"Zed & <Co>" = "https://example.com/?a=1&b=<2>"\n"Bad" = "file:///etc"\n'
    '[routines]\n"start <work> & play" = ["volume 30", "open code"]\n"good night" = ["pause", "sing <b>"]\n'
    '"mute" = ["pause"]\n'
)


def button(widget, label):
    return next(w for w in descendants(widget) if isinstance(w, Gtk.Button) and w.get_label() == label)


def steps_of(window):
    buffer = window.routine_fields[1].get_buffer()
    return buffer, buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)


def marked_lines(window):
    buffer, _ = steps_of(window)
    tag = buffer.get_tag_table().lookup("wrong")
    return [n + 1 for n in range(buffer.get_line_count()) if buffer.get_iter_at_line(n)[1].has_tag(tag)]


def test_websites_are_listed_added_and_removed(tmp_path):
    rig = Rig(tmp_path, LISTS)
    window = rig.window
    rows = window.website_rows
    assert [row.get_title() for row in rows] == ["Bad", "Zed & <Co>"]
    assert rows[0].get_subtitle().startswith("Not used: Only addresses")
    assert rows[1].get_subtitle() == "https://example.com/?a=1&b=<2>"
    assert not any(row.get_use_markup() for row in rows) and rows[1].get_subtitle_lines() == 2
    window.add_website("My blog", "blog.example")
    assert [row.get_title() for row in window.website_rows] == ["Bad", "My blog", "Zed & <Co>"]
    button(window.website_rows[0], "Remove").emit("clicked")
    assert rig.saved().websites == {"Zed & <Co>": "https://example.com/?a=1&b=<2>", "My blog": "https://blog.example"}
    rig.wait()
    assert rig.service.calls == ["restart"]


def test_a_refused_website_says_why_and_restarts_nothing(tmp_path):
    rig = Rig(tmp_path)
    rig.window.add_website("Blog", "ftp://a.example")
    assert "http" in rig.window.last_message
    rig.wait()
    assert rig.service.calls == [] and rig.saved().websites == {}


def test_the_website_dialog_checks_as_you_type(tmp_path):
    rig = Rig(tmp_path)
    window = rig.window
    button(window._website_group, "Add").emit("clicked")
    dialog = window.website_dialog
    name, address = window.website_fields
    assert (name.get_title(), address.get_title()) == ("What you say", "Address")
    assert name.get_activates_default() and address.get_activates_default()
    assert dialog.get_default_response() == "add"
    assert "open YouTube" in name.get_ancestor(Adw.PreferencesGroup).get_description()
    assert not dialog.get_response_enabled("add")
    name.set_text("Blog")
    assert not dialog.get_response_enabled("add") and window.website_note.get_label() == ""
    address.set_text("ftp://<b>.example")
    assert not dialog.get_response_enabled("add") and "http" in window.website_note.get_label()
    assert not window.website_note.get_use_markup() and window.website_note.get_wrap()
    address.set_text("blog.example")
    assert dialog.get_response_enabled("add") and window.website_note.get_label() == ""
    assert not rig.model.user_path.exists()  # nothing is saved before Add
    dialog.emit("response", "add")
    assert rig.saved().websites == {"Blog": "https://blog.example"}


def test_routines_are_listed_with_what_is_wrong(tmp_path):
    rows = Rig(tmp_path, LISTS).window.routine_rows
    assert [row.get_title() for row in rows] == ["good night", "mute", "start <work> & play"]
    assert rows[0].get_subtitle() == "Skipped: Line 2, “sing <b>”: not a command. Write it as you would say it."
    assert rows[1].get_subtitle().startswith("Not used: “mute” already does something")
    assert rows[2].get_subtitle() == "volume 30 · open code"
    assert not any(row.get_use_markup() for row in rows) and rows[2].get_subtitle_lines() == 3


def test_adding_and_removing_routines(tmp_path):
    rig = Rig(tmp_path)
    window = rig.window
    button(window._routine_group, "Add").emit("clicked")
    dialog = window.routine_dialog
    said, view = window.routine_fields
    assert said.get_title() == "When you say" and said.get_activates_default()
    assert dialog.get_default_response() == "save" and dialog.get_response_label("save") == "Add"
    assert not view.get_accepts_tab()  # Tab moves on to the buttons
    assert "one command on each line" in said.get_ancestor(Adw.PreferencesGroup).get_description()
    assert not dialog.get_response_enabled("save")
    said.set_text("start work")
    assert not dialog.get_response_enabled("save") and window.routine_note.get_label() == ""
    view.get_buffer().set_text("volume 30\nsing <b>\nmute")
    assert not dialog.get_response_enabled("save")
    assert window.routine_note.get_label().startswith("Line 2, “sing <b>”: not a command")
    assert not window.routine_note.get_use_markup() and window.routine_note.get_wrap()
    assert marked_lines(window) == [2]
    view.get_buffer().set_text("volume 30\n\nmute")
    assert dialog.get_response_enabled("save") and window.routine_note.get_label() == ""
    assert marked_lines(window) == []
    assert not rig.model.user_path.exists()
    dialog.emit("response", "save")
    assert rig.saved().routines == {"start work": ["volume 30", "mute"]}
    assert [row.get_title() for row in window.routine_rows] == ["start work"]
    button(window.routine_rows[0], "Remove").emit("clicked")
    assert rig.saved().routines == {} and window.routine_rows == []


def test_editing_a_routine(tmp_path):
    rig = Rig(tmp_path, LISTS)
    window = rig.window
    button(window.routine_rows[0], "Edit").emit("clicked")
    dialog = window.routine_dialog
    said, view = window.routine_fields
    assert dialog.get_heading() == "Edit routine" and dialog.get_response_label("save") == "Save"
    assert (said.get_text(), steps_of(window)[1]) == ("good night", "pause\nsing <b>")
    assert not dialog.get_response_enabled("save") and marked_lines(window) == [2]  # said at once
    view.get_buffer().set_text("pause\nlock the screen")
    said.set_text("bed time")
    dialog.emit("response", "save")
    assert rig.saved().routines == {
        "start <work> & play": ["volume 30", "open code"], "mute": ["pause"], "bed time": ["pause", "lock the screen"],
    }


def test_pasted_line_endings_are_lines(tmp_path):
    rig = Rig(tmp_path)
    dialog = rig.window.ask_routine()
    rig.window.routine_fields[0].set_text("start work")
    rig.window.routine_fields[1].get_buffer().set_text("volume 30\rmute\r\npause")
    dialog.emit("response", "save")
    assert rig.saved().routines == {"start work": ["volume 30", "mute", "pause"]}


def test_cancelling_the_routine_dialog_saves_nothing(tmp_path):
    rig = Rig(tmp_path)
    dialog = rig.window.ask_routine()
    rig.window.routine_fields[0].set_text("start work")
    rig.window.routine_fields[1].get_buffer().set_text("mute")
    dialog.emit("response", "cancel")
    assert not rig.model.user_path.exists()


def test_the_new_lists_follow_the_other_two_and_are_disabled_while_the_file_is_damaged(tmp_path):
    window = Rig(tmp_path, "voice = = 1\n").window
    groups = [window._nickname_group, window._correction_group, window._routine_group, window._website_group]
    assert [g.get_title() for g in groups] == ["App nicknames", "Corrections", "Routines", "Websites"]
    assert not any(group.is_sensitive() for group in groups)
    shown = [w for w in descendants(window) if w in groups]
    assert shown == groups


def test_the_low_battery_warning_has_a_switch_that_starts_on(tmp_path):
    rig = Rig(tmp_path)
    switch = rig.window.tasks["battery_warning"]
    assert switch.get_title() == "Low battery warning" and switch.get_active()
    switch.set_active(False)
    assert rig.saved().tasks == {"battery_warning": False}
