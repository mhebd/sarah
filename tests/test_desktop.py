import pytest

from sarah import desktop
from sarah.outcome import Outcome


class Power:
    def __init__(self, level=50):
        self.level, self.sets = level, []

    def __call__(self, name, path, interface, method, signature="()", args=(), **kwargs):
        assert (name, path) == ("org.gnome.SettingsDaemon.Power", "/org/gnome/SettingsDaemon/Power")
        assert args[0] == "org.gnome.SettingsDaemon.Power.Screen" and args[1] == "Brightness"
        if method == "Get":
            return (self.level,)
        assert method == "Set" and signature == "(ssv)"
        self.level = args[2].unpack()
        self.sets.append(self.level)
        return ()


def broken(*args, **kwargs):
    raise OSError("no answer")


@pytest.mark.parametrize(
    "option, amount, before, after",
    [("up", None, 50, 60), ("down", None, 50, 40), ("up", None, 95, 100), ("down", None, 12, 5),
     ("down", None, 0, 5), ("", 30, 50, 30), ("", 0, 50, 5), ("", 500, 50, 100)],
)
def test_brightness(option, amount, before, after):
    power = Power(before)

    assert desktop.brightness(option, amount, call=power) == Outcome(True, f"Brightness {after} percent")
    assert power.sets == [after]


def test_no_backlight():
    power = Power(-1)

    assert desktop.brightness("up", None, call=power) == Outcome(False, "I can't change the brightness of this screen")
    assert power.sets == []


@pytest.mark.parametrize("option, amount", [("mute", None), ("", None), ("", "5")])
def test_brightness_takes_only_its_own_words(option, amount):
    power = Power()

    assert desktop.brightness(option, amount, call=power) == Outcome(False, "I couldn't change the brightness")
    assert power.sets == []


def test_brightness_service_not_there():
    assert desktop.brightness("up", None, call=broken) == Outcome(False, "I couldn't change the brightness")


class Settings:
    def __init__(self, writable=True):
        self.writable, self.values = writable, {}

    def __call__(self, schema, key):
        self.schema = schema
        return self

    def set_string(self, key, value):
        self.values[(self.schema, key)] = value
        return self.writable

    set_boolean = set_string


@pytest.mark.parametrize("on, scheme, word", [(True, "prefer-dark", "on"), (False, "default", "off")])
def test_dark_mode_changes_only_the_colour_scheme(on, scheme, word):
    settings = Settings()

    assert desktop.dark_mode(on, settings=settings) == Outcome(True, f"Dark mode is {word}")
    assert settings.values == {("org.gnome.desktop.interface", "color-scheme"): scheme}


@pytest.mark.parametrize("on, banners, word", [(True, False, "on"), (False, True, "off")])
def test_do_not_disturb_hides_the_banners(on, banners, word):
    settings = Settings()

    assert desktop.do_not_disturb(on, settings=settings) == Outcome(True, f"Do not disturb is {word}")
    assert settings.values == {("org.gnome.desktop.notifications", "show-banners"): banners}


@pytest.mark.parametrize(
    "action, reply",
    [(desktop.dark_mode, "I couldn't change dark mode"), (desktop.do_not_disturb, "I couldn't change do not disturb")],
)
@pytest.mark.parametrize("settings", [lambda schema, key: None, Settings(writable=False), broken])
def test_settings_that_cannot_be_changed(action, reply, settings):
    assert action(True, settings=settings) == Outcome(False, reply)


def test_a_schema_or_key_that_is_not_there_gives_none_instead_of_crashing():
    assert desktop._settings("io.github.mhebd.NoSuchSchema", "key") is None
    assert desktop._settings("org.gnome.desktop.interface", "no-such-key") is None


def nobody_refused(*args, **kwargs):
    raise OSError("No entry for screenshot")


@pytest.mark.parametrize(
    "response, outcome",
    [(0, Outcome(True, "Screenshot saved")),
     (1, Outcome(False, "The screenshot was not allowed")),
     (2, Outcome(False, "I couldn't take a screenshot")),
     (None, Outcome(False, "I couldn't take a screenshot"))],
)
def test_screenshot_answers(response, outcome):
    assert desktop.screenshot(portal=lambda: response, call=nobody_refused) == outcome


@pytest.mark.parametrize("stored, reply", [(["no"], "The screenshot was not allowed"), (["yes"], "I couldn't take a screenshot")])
def test_a_permission_refused_earlier_is_told_apart_from_a_failure(stored, reply):
    def store(name, path, interface, method, signature="()", args=(), **kwargs):
        assert method == "Lookup" and args == ("screenshot", "screenshot")
        return ({"": stored, "other.app": ["no"]}, b"")

    assert desktop.screenshot(portal=lambda: 2, call=store) == Outcome(False, reply)


def test_no_portal():
    assert desktop.screenshot(portal=broken) == Outcome(False, "I couldn't take a screenshot")


class Portal:
    """A session bus with a portal on it, for `_portal_screenshot`."""

    def __init__(self, response=0, handle=None):
        self.response, self.handle, self.log, self.listeners = response, handle, [], {}

    def get_unique_name(self):
        return ":1.42"

    def signal_subscribe(self, sender, interface, member, path, arg0, flags, callback):
        assert (interface, member) == ("org.freedesktop.portal.Request", "Response")
        self.log.append(("subscribe", path))
        self.listeners[len(self.log)] = (path, callback)
        return len(self.log)

    def signal_unsubscribe(self, number):
        del self.listeners[number]

    def call_sync(self, name, path, interface, method, parameters, reply_type, flags, timeout, cancellable):
        from gi.repository import GLib

        self.log.append((method, path))
        if method != "Screenshot":
            return None
        window, options = parameters.unpack()
        assert window == "" and options["interactive"] is False
        handle = self.handle or f"/org/freedesktop/portal/desktop/request/1_42/{options['handle_token']}"
        if self.response is not None:
            def answer(*_):
                for listening, callback in list(self.listeners.values()):
                    if listening == handle:
                        callback(self, ":1.9", handle, "", "Response", GLib.Variant("(ua{sv})", (self.response, {})))
                return False

            source = GLib.idle_source_new()
            source.set_callback(answer)
            source.attach(GLib.MainContext.get_thread_default())
        return GLib.Variant("(o)", (handle,))


@pytest.mark.parametrize("response", [0, 1, 2])
def test_the_portal_is_listened_to_before_it_is_asked(response):
    bus = Portal(response)

    assert desktop._portal_screenshot(bus, timeout_s=5) == response
    assert [step for step, _ in bus.log] == ["subscribe", "Screenshot"]
    assert bus.listeners == {}


def test_an_older_portal_that_picks_its_own_handle():
    bus = Portal(0, handle="/org/freedesktop/portal/desktop/request/1_42/other")

    assert desktop._portal_screenshot(bus, timeout_s=5) == 0
    assert bus.listeners == {}


def test_no_answer_in_time_withdraws_the_question():
    bus = Portal(response=None)

    assert desktop._portal_screenshot(bus, timeout_s=0.05) is None
    assert [step for step, _ in bus.log] == ["subscribe", "Screenshot", "Close"]
    assert bus.listeners == {}


def test_the_user_has_half_a_minute_to_answer():
    assert desktop.PORTAL_WAIT_S == 30


def test_lock():
    calls = []

    assert desktop.lock(call=lambda *a, **k: calls.append(a) or ()) == Outcome(True, "Locking the screen")
    assert calls[0][:4] == ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "Lock")


def test_lock_that_fails():
    assert desktop.lock(call=broken) == Outcome(False, "I couldn't lock the screen")
