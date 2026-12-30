"""The SARAH Settings window. It draws and forwards; the rules live elsewhere."""

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango

from sarah import service as sarah_service
from sarah.apps import SETTINGS_APP
from sarah.config import ConfigError
from sarah.examples import GROUPS
from sarah.intent import MAX_TEACH, Refused, phrase
from sarah.routines import BadStep
from sarah.settings_model import Debouncer, SettingsModel, offset_for, position_for
from sarah.replies import TEST_SENTENCES
from sarah.speech import Speaker
from sarah.tasks import TASKS
from sarah.trainer import Retraining
from sarah.voices import VOICES, get_voice
from sarah.windows import Placer

RESTART_DELAY_MS = 1000
APPLICATION_ID = "org.sarah.Settings"


def _in_thread(work, done) -> None:
    def run():
        try:
            value, error = work(), None
        except Exception as raised:
            value, error = None, raised
        GLib.idle_add(lambda: done(value, error) and None)

    # not a daemon: closing the window must not stop SARAH being started again
    threading.Thread(target=run).start()


def _on_main(function, *args) -> None:
    if threading.current_thread() is threading.main_thread():
        function(*args)
    else:
        GLib.idle_add(lambda: function(*args) and None)


def _row(kind, title: str, subtitle: str = ""):
    row = kind()
    row.set_use_markup(False)  # names and paths may hold & and <
    row.set_title(title)
    if subtitle:
        row.set_subtitle(subtitle)
    return row


def _button(label: str, clicked, **properties) -> Gtk.Button:
    button = Gtk.Button(label=label, valign=Gtk.Align.CENTER, **properties)
    button.connect("clicked", lambda _: clicked())
    return button


class SettingsWindow(Adw.ApplicationWindow):
    def __init__(
        self, app, model: SettingsModel, service, retraining, speaker,
        background=_in_thread, schedule=GLib.timeout_add, unschedule=GLib.source_remove,
    ):
        super().__init__(**({"application": app} if app else {}))
        self._model, self._service, self._retraining = model, service, retraining
        self._make_speaker, self._background = speaker, background
        self._restart = Debouncer(RESTART_DELAY_MS, schedule, unschedule)
        self._loading = self._applying = self._training = False
        self._awaiting_choice = self._closing = False
        self._operations = 0  # start/stop calls not yet finished
        self._status = None
        self._switches = {}  # what each service switch was last asked or found to be
        self._status_error = ""
        self.training_lines: list[str] = []
        self.last_message = ""
        self.choice_dialog = None
        self._training_dialog = None
        self.commands_dialog = None
        self.command_rows: list[Adw.ActionRow] = []
        self.correction_fields: tuple[Adw.EntryRow, Adw.EntryRow] | None = None  # of the last add dialog
        self.correction_note: Gtk.Label | None = None
        self.website_dialog: Adw.AlertDialog | None = None  # the last one opened, with its fields
        self.website_fields: tuple[Adw.EntryRow, Adw.EntryRow] | None = None
        self.website_note: Gtk.Label | None = None
        self.routine_dialog: Adw.AlertDialog | None = None
        self.routine_fields: tuple[Adw.EntryRow, Gtk.TextView] | None = None
        self.routine_note: Gtk.Label | None = None
        self._build()
        self.connect("close-request", lambda _: self._on_close())
        # open with nothing selected: a stray Space must not switch the microphone
        self.connect("map", lambda _: GLib.idle_add(lambda: self.set_focus(None)))
        self._show_settings()
        self.refresh_status()

    # layout

    def _build(self) -> None:
        self.set_title("SARAH Settings")
        self.set_default_size(600, 780)
        page = Adw.PreferencesPage()

        self.general = Adw.PreferencesGroup(title="General")
        self.listening = _row(Adw.SwitchRow, "SARAH is listening")
        self.listening.connect("notify::active", lambda row, _: self._toggle_listening(row.get_active()))
        self.at_login = _row(Adw.SwitchRow, "Start when I log in")
        self.at_login.connect("notify::active", lambda row, _: self._toggle_login(row.get_active()))
        self.hide_mic = _row(Adw.SwitchRow, "Hide the microphone icon", "For SARAH only; her tray icon stays")
        self.hide_mic.connect("notify::active", lambda row, _: self._save("hide_mic_icon", row.get_active()))
        for row in (self.listening, self.at_login, self.hide_mic):
            self.general.add(row)

        voice_group = Adw.PreferencesGroup(title="Replies")
        self.speak = _row(Adw.SwitchRow, "Speak replies")
        self.speak.connect("notify::active", lambda row, _: self._save("voice", row.get_active()))
        self.voice = _row(Adw.ComboRow, "Voice")
        self.voice.set_model(Gtk.StringList.new([v.label for v in VOICES]))
        self.voice.connect("notify::selected", lambda row, _: self._save("voice_name", VOICES[row.get_selected()].key))
        self.voice.add_suffix(_button("Test", self.test_voice))
        self.popup_on_open = _row(Adw.SwitchRow, "Popup after a command", "Problems are still shown")
        self.popup_on_open.connect("notify::active", lambda row, _: self._save("popup_on_open", row.get_active()))
        for row in (self.speak, self.voice, self.popup_on_open):
            voice_group.add(row)

        wake_group = Adw.PreferencesGroup(title="Wake word")
        self.plain = _row(Adw.SwitchRow, "Wake on “Sarah” without “Hey”")
        self.plain.connect("notify::active", lambda row, _: self._save("allow_plain_sarah", row.get_active()))
        sensitivity_row = _row(Adw.ActionRow, "Sensitivity", "More: wakes more easily")
        self.sensitivity = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.0625)
        self.sensitivity.set_draw_value(False)
        controllers = self.sensitivity.observe_controllers()
        for controller in (controllers.get_item(i) for i in range(controllers.get_n_items())):
            if isinstance(controller, Gtk.EventControllerScroll):
                # scrolling the page must not move the slider as it passes underneath
                controller.set_propagation_phase(Gtk.PropagationPhase.NONE)
        self.sensitivity.set_size_request(220, -1)
        self.sensitivity.add_mark(0, Gtk.PositionType.BOTTOM, "less")
        self.sensitivity.add_mark(1, Gtk.PositionType.BOTTOM, "more")
        self.sensitivity.connect("value-changed", lambda scale: self._save("threshold_offset", offset_for(scale.get_value())))
        sensitivity_row.add_suffix(self.sensitivity)
        retrain_row = _row(Adw.ActionRow, "Retrain my voice", "About two minutes; SARAH pauses meanwhile")
        retrain_row.add_suffix(_button("Start", self.start_retraining))
        for row in (self.plain, sensitivity_row, retrain_row):
            wake_group.add(row)

        task_group = Adw.PreferencesGroup(title="Tasks", description="What SARAH may do")
        self.tasks = {}
        for task in TASKS:
            row = self.tasks[task.key] = _row(Adw.SwitchRow, task.label)
            row.connect("notify::active", lambda row, _, key=task.key: self._save_task(key, row.get_active()))
            task_group.add(row)

        self._nickname_group = Adw.PreferencesGroup(title="App nicknames", description="What you say, and the app it opens")
        self._nickname_group.set_header_suffix(_button("Add", self._ask_nickname, css_classes=["flat"]))
        self.nickname_rows: list[Adw.ActionRow] = []

        self._correction_group = Adw.PreferencesGroup(
            title="Corrections",
            description="What SARAH mishears, and the command you meant. "
            "For an app name she mishears, add an app nickname instead.",
        )
        self._correction_group.set_header_suffix(_button("Add", self.ask_correction, css_classes=["flat"]))
        self.correction_rows: list[Adw.ActionRow] = []

        self._routine_group = Adw.PreferencesGroup(
            title="Routines", description="A phrase of your own that does several things, such as “start work”."
        )
        self._routine_group.set_header_suffix(_button("Add", self.ask_routine, css_classes=["flat"]))
        self.routine_rows: list[Adw.ActionRow] = []

        self._website_group = Adw.PreferencesGroup(
            title="Websites",
            description="Say “open YouTube” to open one in your browser. An app or folder of that name comes first.",
        )
        self._website_group.set_header_suffix(_button("Add", self.ask_website, css_classes=["flat"]))
        self.website_rows: list[Adw.ActionRow] = []

        self._config_groups = (
            voice_group, wake_group, task_group, self._nickname_group, self._correction_group,
            self._routine_group, self._website_group,  # the longest list is last
        )
        for group in (self.general, *self._config_groups):
            page.add(group)

        self.banner = Adw.Banner()
        self.banner.set_use_markup(False)
        self.banner.connect("button-clicked", lambda _: self.reset())
        self._toasts = Adw.ToastOverlay(child=page, vexpand=True)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.banner)
        content.append(self._toasts)
        # in the header bar, so that it is in view however far the page is scrolled, and never disabled
        self.commands_button = _button("Commands", self.show_commands, tooltip_text="What you can say")
        header = Adw.HeaderBar()
        header.pack_start(self.commands_button)
        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(content)
        self.set_content(view)

    # the list of commands

    def show_commands(self) -> None:
        page = Adw.PreferencesPage()
        self.command_rows = []
        for title, rows in GROUPS:
            group = Adw.PreferencesGroup(title=title)
            for said, does in rows:
                row = _row(Adw.ActionRow, said, does)
                self.command_rows.append(row)
                group.add(row)
            page.add(group)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(page)
        self.commands_dialog = Adw.Dialog(title="Commands", content_width=520, content_height=640, child=view)
        if self.get_visible():
            self.commands_dialog.present(self)

    # showing

    def _message(self, text: str) -> None:
        self.last_message = text
        toast = Adw.Toast()
        toast.set_use_markup(False)
        toast.set_title(text)
        self._toasts.add_toast(toast)

    def _show_settings(self) -> None:
        config = self._model.config()
        self._loading = True
        try:
            if config:
                self.speak.set_active(config.voice)
                self.popup_on_open.set_active(config.popup_on_open)
                self.hide_mic.set_active(config.hide_mic_icon)
                self.voice.set_selected(VOICES.index(get_voice(config.voice_name)))
                self.plain.set_active(config.allow_plain_sarah)
                self.sensitivity.set_value(position_for(config.threshold_offset))
                for task in TASKS:
                    self.tasks[task.key].set_active(config.tasks.get(task.key, True))
                self._show_nicknames()
                self._show_corrections()
                self._show_routines()
                self._show_websites()
        finally:
            self._loading = False
        self._show_state()

    def _show_nicknames(self) -> None:
        for row in self.nickname_rows:
            self._nickname_group.remove(row)
        self.nickname_rows = []
        for spoken, _, name in self._model.nicknames():
            row = _row(Adw.ActionRow, spoken, name or "not installed")
            row.add_suffix(_button("Remove", lambda said=spoken: self.remove_nickname(said), css_classes=["flat"]))
            self._nickname_group.add(row)
            self.nickname_rows.append(row)

    def _show_corrections(self) -> None:
        for row in self.correction_rows:
            self._correction_group.remove(row)
        self.correction_rows = []
        for heard, meant, problem in self._model.corrections():
            row = _row(Adw.ActionRow, heard, f"Not used: {problem}" if problem else f"Understood as “{meant}”")
            row.add_suffix(_button("Remove", lambda said=heard: self.remove_correction(said), css_classes=["flat"]))
            self._correction_group.add(row)
            self.correction_rows.append(row)

    def _show_routines(self) -> None:
        for row in self.routine_rows:
            self._routine_group.remove(row)
        self.routine_rows = []
        for name, steps, refused, skipped in self._model.routines():
            if refused:
                subtitle = f"Not used: {refused}"
            else:
                subtitle = "\n".join(f"Skipped: {why}" for why in skipped)
            row = _row(Adw.ActionRow, name, subtitle or " · ".join(steps))
            if not subtitle:
                row.set_subtitle_lines(3)  # ten commands need not all be in view
            row.add_suffix(_button("Edit", lambda said=name: self.ask_routine(said), css_classes=["flat"]))
            row.add_suffix(_button("Remove", lambda said=name: self.remove_routine(said), css_classes=["flat"]))
            self._routine_group.add(row)
            self.routine_rows.append(row)

    def _show_websites(self) -> None:
        for row in self.website_rows:
            self._website_group.remove(row)
        self.website_rows = []
        for name, address, problem in self._model.websites():
            row = _row(Adw.ActionRow, name, f"Not used: {problem}" if problem else address)
            row.set_subtitle_lines(2)  # an address may be very long
            row.add_suffix(_button("Remove", lambda said=name: self.remove_website(said), css_classes=["flat"]))
            self._website_group.add(row)
            self.website_rows.append(row)

    def _show_state(self) -> None:
        """The banner, the status line and what can be used right now."""
        problem = self._model.problem()
        status = self._status
        for group in self._config_groups:
            group.set_sensitive(self._model.error is None and not self._training)
        self.general.set_sensitive(not self._training)
        self.hide_mic.set_sensitive(self._model.error is None)

        if self._training:
            line = "Retraining your voice"
        elif status is None:
            line = ""
        elif self._applying:
            line = "Applying…"
        elif status.running:
            line = "SARAH is listening" if status.ready else "SARAH is starting…"
        else:
            line = "SARAH stopped after repeated errors" if status.failed else "SARAH is off"
        self.general.set_description(line)

        if problem is None and status is not None and status.failed:
            problem = "SARAH stopped after repeated errors. See: journalctl --user -u sarah"
        problem = problem or self._status_error
        self.banner.set_title(problem or "")
        self.banner.set_button_label("Reset to defaults" if self._model.error else None)
        self.banner.set_revealed(bool(problem))

    # the service

    def refresh_status(self) -> None:
        def done(status, error):
            if self._closing or self._operations:
                return
            self._status_error = str(error) if error else ""
            if status:
                self._status = status
                if not self._restart.pending and (status.ready or not status.running):
                    self._applying = False
                self._loading = True
                # recorded first: the switch may report the change after `_loading` is over
                self._switches = {"listening": status.running, "login": status.at_login}
                self.listening.set_active(status.running)
                self.at_login.set_active(status.at_login)
                self._loading = False
            self._show_state()

        self._background(self._service.status, done)

    def poll(self) -> bool:
        """For a repeating timer: False once the window has closed."""
        if not self._closing:
            self.refresh_status()
        return not self._closing

    def _drive(self, action) -> None:
        self._operations += 1

        def done(_, error):
            self._operations -= 1
            if error:
                self._message(str(error))
            self.refresh_status()

        self._background(action, done)

    def _toggle(self, name: str, on: bool, action) -> None:
        if not self._loading and self._switches.get(name) != on:
            self._switches[name] = on
            self._drive(lambda: action(on))

    def _toggle_listening(self, on: bool) -> None:
        self._toggle("listening", on, self._service.set_listening)

    def _toggle_login(self, on: bool) -> None:
        self._toggle("login", on, self._service.set_at_login)

    # settings

    def _change(self, save) -> bool:
        if self._loading:
            return False
        try:
            saved = save()
        except (OSError, ConfigError) as error:
            self._message(str(error))
            self._show_settings()
            return False
        if saved is False:
            return False
        if self._status and self._status.running:
            self._applying = True
        self._restart.call(self._apply)
        self._show_state()
        return True

    def _save(self, key: str, value) -> None:
        self._change(lambda: self._model.set(key, value))

    def _save_task(self, key: str, on: bool) -> None:
        self._change(lambda: self._model.set_task(key, on))

    def _apply(self) -> None:
        """Restart SARAH, if running, so she reads the new settings."""

        def work():
            if self._service.status().running:
                self._service.restart()

        def done(_, error):
            if error:
                self._applying = False
                self._message(str(error))
            self.refresh_status()

        self._background(work, done)

    def reset(self) -> None:
        def aside():
            self._model.reset()

        if self._change(aside):
            self._show_settings()

    def add_nickname(self, spoken: str, app_id: str) -> None:
        if self._change(lambda: self._model.add_alias(spoken, app_id)):
            self._show_settings()
        else:
            self._message("Type what you say and pick an app.")

    def remove_nickname(self, spoken: str) -> None:
        if self._change(lambda: self._model.remove_alias(spoken)):
            self._show_settings()

    def _ask_nickname(self) -> None:
        apps = self._model.app_choices()
        said = Adw.EntryRow(title="What you say")
        chosen = _row(Adw.ComboRow, "App to open")
        chosen.set_model(Gtk.StringList.new([app.name for app in apps]))
        chosen.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        chosen.set_enable_search(True)
        fields = Adw.PreferencesGroup()
        fields.add(said)
        fields.add(chosen)
        dialog = Adw.AlertDialog(heading="Add a nickname", extra_child=fields)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("add", "Add")

        def answered(_, response):
            if response == "add" and apps:
                self.add_nickname(said.get_text(), apps[chosen.get_selected()].id)

        dialog.connect("response", answered)
        dialog.present(self)

    def add_correction(self, heard: str, understand: str) -> None:
        try:
            if self._change(lambda: self._model.add_correction(heard, understand)):
                self._show_settings()
        except Refused as refused:
            self._message(str(refused))

    def remove_correction(self, heard: str) -> None:
        if self._change(lambda: self._model.remove_correction(heard)):
            self._show_settings()

    def ask_correction(self, heard: str = "") -> Adw.AlertDialog:
        """The add dialog. "Add" works only for what may be taught, so typing is never lost."""
        said = Adw.EntryRow(title="When SARAH hears", activates_default=True)
        meant = Adw.EntryRow(title="Understand", activates_default=True)
        said.set_text(heard)
        fields = Adw.PreferencesGroup(
            description="Type the command without “Hey Sarah”, for example “next song” or “open Files”."
        )
        fields.add(said)
        fields.add(meant)
        note = Gtk.Label(wrap=True, xalign=0, css_classes=["error"])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(fields)
        box.append(note)
        dialog = Adw.AlertDialog(heading="Add a correction", extra_child=box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("add", "Add")
        dialog.set_default_response("add")
        dialog.set_focus(meant if heard else said)

        def check(*_):
            try:
                problem = self._model.check_correction(said.get_text(), meant.get_text())
            except (OSError, ConfigError) as error:
                problem = str(error)
            dialog.set_response_enabled("add", problem is None)
            # nothing to complain of before both have been typed in
            typed = said.get_text().strip() and meant.get_text().strip()
            note.set_label(problem if problem and typed else "")

        said.connect("changed", check)
        meant.connect("changed", check)
        check()

        def answered(_, response):
            if response == "add":
                self.add_correction(said.get_text(), meant.get_text())

        dialog.connect("response", answered)
        self.correction_fields, self.correction_note = (said, meant), note
        if self.get_visible():
            dialog.present(self)
        return dialog

    def add_website(self, name: str, address: str) -> None:
        try:
            if self._change(lambda: self._model.add_website(name, address)):
                self._show_settings()
        except Refused as refused:
            self._message(str(refused))

    def remove_website(self, name: str) -> None:
        if self._change(lambda: self._model.remove_website(name)):
            self._show_settings()

    def ask_website(self) -> Adw.AlertDialog:
        """The add dialog; as with corrections, "Add" works only for what may be saved."""
        name = Adw.EntryRow(title="What you say", activates_default=True)
        address = Adw.EntryRow(title="Address", activates_default=True, input_purpose=Gtk.InputPurpose.URL)
        fields = Adw.PreferencesGroup(
            description="For example “YouTube” and youtube.com, then say “Hey Sarah, open YouTube”."
        )
        fields.add(name)
        fields.add(address)
        note = Gtk.Label(wrap=True, xalign=0, css_classes=["error"])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(fields)
        box.append(note)
        dialog = Adw.AlertDialog(heading="Add a website", extra_child=box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("add", "Add")
        dialog.set_default_response("add")
        dialog.set_focus(name)

        def check(*_):
            try:
                problem = self._model.check_website(name.get_text(), address.get_text())
            except (OSError, ConfigError) as error:
                problem = str(error)
            dialog.set_response_enabled("add", problem is None)
            typed = name.get_text().strip() and address.get_text().strip()
            note.set_label(problem if problem and typed else "")

        name.connect("changed", check)
        address.connect("changed", check)
        check()

        def answered(_, response):
            if response == "add":
                self.add_website(name.get_text(), address.get_text())

        dialog.connect("response", answered)
        self.website_dialog, self.website_fields, self.website_note = dialog, (name, address), note
        if self.get_visible():
            dialog.present(self)
        return dialog

    def save_routine(self, said: str, lines: list[str], replaces: str | None = None) -> None:
        try:
            if self._change(lambda: self._model.save_routine(said, lines, replaces)):
                self._show_settings()
        except Refused as refused:
            self._message(str(refused))

    def remove_routine(self, name: str) -> None:
        if self._change(lambda: self._model.remove_routine(name)):
            self._show_settings()

    def ask_routine(self, name: str | None = None) -> Adw.AlertDialog:
        """The dialog for a new routine, or for the saved one called `name`."""
        said = Adw.EntryRow(title="When you say", activates_default=True)
        fields = Adw.PreferencesGroup(
            description="Type your phrase, then one command on each line as you would say it, "
            "such as “open Terminal on second workspace” or “volume 30”."
        )
        fields.add(said)
        view = Gtk.TextView(
            accepts_tab=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
            top_margin=8, bottom_margin=8, left_margin=8, right_margin=8,
        )
        buffer = view.get_buffer()
        wrong = buffer.create_tag("wrong", underline=Pango.Underline.ERROR)
        scroller = Gtk.ScrolledWindow(
            child=view, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
            min_content_height=130, max_content_height=240,
        )
        steps = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        steps.append(Gtk.Label(label="What SARAH does", xalign=0, mnemonic_widget=view, css_classes=["heading"]))
        steps.append(Gtk.Frame(child=scroller))
        note = Gtk.Label(wrap=True, xalign=0, css_classes=["error"])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for child in (fields, steps, note):
            box.append(child)
        dialog = Adw.AlertDialog(heading="Edit routine" if name else "Add a routine", extra_child=box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("save", "Save" if name else "Add")
        dialog.set_default_response("save")
        dialog.set_focus(view if name else said)
        if name:
            said.set_text(name)
            config = self._model.config()
            buffer.set_text("\n".join(config.routines.get(name, []) if config else []))

        def lines() -> list[str]:
            return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False).splitlines()

        def check(*_):
            try:
                problem = self._model.check_routine(said.get_text(), lines(), replaces=name)
            except (OSError, ConfigError) as error:
                problem = error
            dialog.set_response_enabled("save", problem is None)
            typed = said.get_text().strip() and any(line.strip() for line in lines())
            note.set_label(str(problem) if problem and typed else "")
            buffer.remove_tag(wrong, buffer.get_start_iter(), buffer.get_end_iter())
            if typed and isinstance(problem, BadStep):
                _, start = buffer.get_iter_at_line(problem.line - 1)
                end = start.copy()
                if not end.ends_line():
                    end.forward_to_line_end()
                buffer.apply_tag(wrong, start, end)

        said.connect("changed", check)
        buffer.connect("changed", check)
        check()

        def answered(_, response):
            if response == "save":
                self.save_routine(said.get_text(), lines(), name)

        dialog.connect("response", answered)
        self.routine_dialog, self.routine_fields, self.routine_note = dialog, (said, view), note
        if self.get_visible():
            dialog.present(self)
        return dialog

    def come_forward(self) -> None:
        """Raise the window. GNOME lets no program raise its own from the background; SARAH's
        extension can, and without it the desktop says that the window is ready."""
        self._background(lambda: Placer().switch(SETTINGS_APP.id, SETTINGS_APP.name), lambda value, error: None)

    def teach(self, heard: str) -> None:
        """From a popup's button: the add dialog with what was heard, unless that would disturb."""
        if self._training or self.get_visible_dialog() is not None or self._model.config() is None:
            return
        self.ask_correction(phrase(heard[:MAX_TEACH]))

    def test_voice(self) -> None:
        voice = VOICES[self.voice.get_selected()]
        speaker = self._make_speaker(voice.key)

        def work():
            if not speaker.load():
                return "That voice is not ready. Run: python -m sarah setup"
            return "" if speaker.say(TEST_SENTENCES[voice.language]) else "The voice could not be played."

        def done(problem, error):
            if not self._closing and (problem or error):
                self._message(problem or str(error))

        self._background(work, done)

    # retraining

    def start_retraining(self) -> None:
        if self._training:
            return
        self._training, self._applying = True, False
        waiting = self._restart.pending
        self._restart.cancel()  # training stops SARAH and starts her again itself
        self.training_lines = []
        self._show_training_dialog()
        self._show_state()

        def done(outcome, error):
            if self._closing:
                return
            if outcome == "poor":
                self._ask_choice()
                return
            if outcome == "saved":
                self._end_training("Voice training saved.")
            elif outcome == "cancelled":
                self._end_training("Retraining cancelled. Your old voice training is kept.")
            else:
                reason = error or self._retraining.error
                self._end_training(f"Retraining failed: {reason}. Your old voice training is kept.")
            if waiting and outcome != "saved":
                self._restart.call(self._apply)

        self._background(lambda: self._retraining.run(self._say), done)

    def _say(self, line: str) -> None:
        _on_main(self._add_training_line, line)

    def _add_training_line(self, line: str) -> None:
        self.training_lines.append(line)
        if self._training_dialog:
            self._prompt.set_label(line.strip())
            self._history.set_label("\n".join(s.strip() for s in self.training_lines[-6:-1]))

    def _show_training_dialog(self) -> None:
        self._close_training_dialog()
        self._prompt = Gtk.Label(label="Getting ready…", wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-2"])
        self._history = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"], vexpand=True, valign=Gtk.Align.END)
        stop = Gtk.Button(label="Cancel", halign=Gtk.Align.CENTER, css_classes=["pill"])
        stop.connect("clicked", lambda button: (button.set_sensitive(False), self._retraining.cancel()))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_start=24, margin_end=24, margin_bottom=24)
        for child in (self._history, self._prompt, stop):
            box.append(child)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(box)
        dialog = Adw.Dialog(title="Retrain my voice", content_width=460, content_height=420, child=view)
        dialog.connect("closed", self._training_dialog_closed)
        self._training_dialog = dialog
        if self.get_visible():
            dialog.present(self)

    def _training_dialog_closed(self, dialog) -> None:
        if dialog is self._training_dialog:  # closed by the user, not by us
            self._training_dialog = None
            if self._training and not self._awaiting_choice:
                self._retraining.cancel()

    def _close_training_dialog(self) -> None:
        dialog, self._training_dialog = self._training_dialog, None
        if dialog:
            dialog.force_close()

    def _ask_choice(self) -> None:
        self._awaiting_choice = True
        self._close_training_dialog()
        result = self._retraining.result
        reasons = []
        if not result.clear:
            reasons.append("The background sounded too close to your voice.")
        if result.missed:
            reasons.append(f"{result.missed} of 6 checks were not recognised.")
        dialog = Adw.AlertDialog(heading="The new training is weak", body="\n".join(reasons))
        dialog.add_response("new", "Keep the new one")
        if self._retraining.has_old:
            dialog.add_response("old", "Keep the old one")
        dialog.add_response("again", "Train again")
        dialog.set_close_response("old" if self._retraining.has_old else "discard")
        dialog.connect("response", lambda _, response: self.choose(response))
        self.choice_dialog = dialog
        if self.get_visible():
            dialog.present(self)

    def choose(self, response: str) -> None:
        if not self._awaiting_choice:
            return
        self._awaiting_choice = False
        if response == "again":
            self._training = False
            self.start_retraining()
            return
        keep = response == "new"

        def done(_, error):
            if self._closing:
                return
            reason = error or self._retraining.error
            saved = "Voice training saved." if keep else "Your old voice training is kept."
            self._end_training(str(reason) if reason else saved)

        self._background(lambda: self._retraining.finish(keep), done)

    def _end_training(self, message: str) -> None:
        self._training = False
        self._close_training_dialog()
        self._message(self._retraining.error or message)
        self._show_state()
        self.refresh_status()

    # closing

    def _on_close(self) -> bool:
        if self._closing:
            return False
        self._closing = True
        if self._training:
            if not self._awaiting_choice:
                self._retraining.cancel()
            # waits for the run to end, then starts SARAH again if she was on
            self._background(lambda: self._retraining.finish(False), lambda value, error: None)
        self._restart.flush()
        return False

    def close_window(self) -> None:
        self._on_close()
        self.close()


def build_window(app, model, service, retraining, speaker, **hooks) -> SettingsWindow:
    return SettingsWindow(app, model, service, retraining, speaker, **hooks)


def run_window(defaults_path: Path, user_path: Path, voiceprint_path: Path, teach: str | None = None) -> int:
    """Open the window, or bring the open one forward; `teach` is heard text to make a correction of."""
    app = Adw.Application(application_id=APPLICATION_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    app.add_main_option("teach", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING, "Teach what was heard", "TEXT")

    def command_line(app, line) -> int:
        """Every launch ends up here, in the first one's process."""
        window = app.get_active_window()
        already_open = window is not None
        if window is None:
            window = build_window(
                app, SettingsModel(defaults_path, user_path, voiceprint_path), sarah_service,
                Retraining(voiceprint_path, sarah_service.LOCK_PATH), Speaker,
            )
            GLib.timeout_add_seconds(2, window.poll)
        window.present()
        heard = line.get_options_dict().lookup_value("teach", GLib.VariantType("s"))
        if heard is not None:
            if already_open:  # a new window gets the focus by itself
                window.come_forward()
            window.teach(heard.get_string())
        return 0

    app.connect("command-line", command_line)
    return app.run(["sarah-settings", *([] if teach is None else [f"--teach={teach}"])])
