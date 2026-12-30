"""Brightness, dark mode, do not disturb, screenshots and the lock screen."""

import secrets

from sarah.outcome import Outcome, dbus_call

POWER = ("org.gnome.SettingsDaemon.Power", "/org/gnome/SettingsDaemon/Power")
SCREEN = "org.gnome.SettingsDaemon.Power.Screen"
STEP, DIMMEST = 10, 5  # a screen at 0 cannot be seen
PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
# time to answer the desktop's question the first time; SARAH does not listen meanwhile
PORTAL_WAIT_S = 30

NO_BACKLIGHT = Outcome(False, "I can't change the brightness of this screen")
NOT_ALLOWED = Outcome(False, "The screenshot was not allowed")
NO_SCREENSHOT = Outcome(False, "I couldn't take a screenshot")


def brightness(option: str, amount: int | None = None, call=dbus_call) -> Outcome:
    """`option` is up or down. An `amount` in percent sets the brightness instead."""

    def properties(method: str, signature: str, args: tuple) -> tuple:
        return call(*POWER, "org.freedesktop.DBus.Properties", method, signature, args)

    try:
        from gi.repository import GLib

        if amount is None:
            step = {"up": STEP, "down": -STEP}[option]
        elif type(amount) is not int:
            raise ValueError("not a number")
        level = properties("Get", "(ss)", (SCREEN, "Brightness"))[0]
        if level < 0:  # GNOME's way of saying there is no backlight
            return NO_BACKLIGHT
        level = max(DIMMEST, min(100, level + step if amount is None else amount))
        properties("Set", "(ssv)", (SCREEN, "Brightness", GLib.Variant("i", level)))
        return Outcome(True, f"Brightness {level} percent")
    except Exception:
        return Outcome(False, "I couldn't change the brightness")


def _settings(schema_id: str, key: str):
    """GNOME's settings, or None without that key: asking Gio for a missing one ends the program."""
    from gi.repository import Gio

    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup(schema_id, True) if source else None
    if schema is None or not schema.has_key(key):
        return None
    return Gio.Settings.new(schema_id)


def _write(settings, schema: str, key: str, value: str | bool) -> bool:
    try:
        found = settings(schema, key)
        if found is None:
            return False
        setter = found.set_boolean if isinstance(value, bool) else found.set_string
        return bool(setter(key, value))
    except Exception:
        return False


def dark_mode(on: bool, settings=_settings) -> Outcome:
    """The colour scheme only, as GNOME's own switch does."""
    value = "prefer-dark" if on else "default"
    if not _write(settings, "org.gnome.desktop.interface", "color-scheme", value):
        return Outcome(False, "I couldn't change dark mode")
    return Outcome(True, f"Dark mode is {'on' if on else 'off'}")


def do_not_disturb(on: bool, settings=_settings) -> Outcome:
    """No notification banners, as GNOME's own switch does."""
    if not _write(settings, "org.gnome.desktop.notifications", "show-banners", not on):
        return Outcome(False, "I couldn't change do not disturb")
    return Outcome(True, f"Do not disturb is {'on' if on else 'off'}")


def _portal_screenshot(bus=None, timeout_s: float = PORTAL_WAIT_S) -> int | None:
    """Ask the desktop portal for a screenshot and wait for its answer.

    Returns the portal's response code (0 done, 1 cancelled, 2 anything else), or None if none came in time.
    """
    from gi.repository import Gio, GLib

    context = GLib.MainContext.new()
    context.push_thread_default()  # the answer arrives here, apart from anything else SARAH runs
    subscriptions = []
    try:
        bus = bus or Gio.bus_get_sync(Gio.BusType.SESSION)
        answers = []

        def answered(connection, sender, path, interface, signal, parameters, *data):
            answers.append(parameters.unpack()[0])

        def listen(path: str) -> None:
            subscriptions.append(bus.signal_subscribe(
                PORTAL, "org.freedesktop.portal.Request", "Response", path, None,
                Gio.DBusSignalFlags.NONE, answered,
            ))

        token = f"sarah{secrets.token_hex(8)}"
        sender = bus.get_unique_name().lstrip(":").replace(".", "_")
        expected = f"{PORTAL_PATH}/request/{sender}/{token}"
        listen(expected)  # before asking, or a quick answer is missed
        options = {"handle_token": GLib.Variant("s", token), "interactive": GLib.Variant("b", False)}
        handle = bus.call_sync(
            PORTAL, PORTAL_PATH, "org.freedesktop.portal.Screenshot", "Screenshot",
            GLib.Variant("(sa{sv})", ("", options)), None, Gio.DBusCallFlags.NONE, 5000, None,
        ).unpack()[0]
        if handle != expected:  # portals before 0.9 choose their own
            listen(handle)

        late = []
        deadline = GLib.timeout_source_new(int(timeout_s * 1000))
        deadline.set_callback(lambda *data: late.append(True))
        deadline.attach(context)
        while not answers and not late:
            context.iteration(True)
        deadline.destroy()
        if answers:
            return answers[0]
        try:  # or the question stays on screen, and a later yes takes a picture unannounced
            bus.call_sync(
                PORTAL, handle, "org.freedesktop.portal.Request", "Close", None, None,
                Gio.DBusCallFlags.NONE, 2000, None,
            )
        except Exception:
            pass
        return None
    finally:
        for number in subscriptions:
            bus.signal_unsubscribe(number)
        context.pop_thread_default()


def _refused_before(call) -> bool:
    """Whether the user has told the portal that SARAH may not take screenshots."""
    try:
        permissions = call(
            "org.freedesktop.impl.portal.PermissionStore", "/org/freedesktop/impl/portal/PermissionStore",
            "org.freedesktop.impl.portal.PermissionStore", "Lookup", "(ss)", ("screenshot", "screenshot"),
        )[0]
        return permissions.get("") == ["no"]  # "" is a program outside a sandbox
    except Exception:  # nothing has been asked yet
        return False


def screenshot(portal=_portal_screenshot, call=dbus_call) -> Outcome:
    """Through the desktop portal, which asks the user's permission itself and saves the file."""
    try:
        response = portal()
    except Exception:
        return NO_SCREENSHOT
    if response == 0:
        return Outcome(True, "Screenshot saved")
    # the portal answers a refused permission with 2, the same as a failure
    if response == 1 or (response == 2 and _refused_before(call)):
        return NOT_ALLOWED
    return NO_SCREENSHOT


def lock(call=dbus_call) -> Outcome:
    try:
        call("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "Lock")
    except Exception:
        return Outcome(False, "I couldn't lock the screen")
    return Outcome(True, "Locking the screen")
