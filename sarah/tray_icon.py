"""The tray icon itself. Run by `Tray`; reports on stdout, ends when stdin closes."""

import os
import signal
import sys
import threading
from pathlib import Path

from sarah.apps import SETTINGS_APP, launch

ICONS = Path(__file__).parent / "icons"


def _say(word: str) -> None:
    try:
        # unbuffered: nothing is left behind to fail again as the process ends
        os.write(sys.stdout.fileno(), f"{word}\n".encode())
    except OSError:
        pass  # SARAH has gone; the closed input ends this process


def run_tray() -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
    from gi.repository import GLib, Gtk

    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C in a terminal ends it quietly
    indicator = AppIndicator.Indicator.new_with_path(
        "sarah", "sarah-tray-symbolic",
        AppIndicator.IndicatorCategory.APPLICATION_STATUS, str(ICONS),
    )
    indicator.set_title("SARAH")
    indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)

    menu = Gtk.Menu()
    state = Gtk.MenuItem(label="SARAH is listening")
    state.set_sensitive(False)
    settings = Gtk.MenuItem(label="SARAH Settings…")
    settings.connect("activate", lambda _: launch(SETTINGS_APP))
    off = Gtk.MenuItem(label="Turn SARAH off")
    off.connect("activate", lambda _: _say("off"))
    for item in (state, Gtk.SeparatorMenuItem(), settings, off):
        menu.append(item)
    menu.show_all()
    indicator.set_menu(menu)

    # the signal also fires as the indicator is destroyed, so it must not rely on locals
    def report(_, connected: bool) -> None:
        _say("shown" if connected else "hidden")

    indicator.connect("connection-changed", report)
    report(indicator, indicator.get_property("connected"))

    def watch_sarah() -> None:
        sys.stdin.read()  # returns when SARAH closes it, or dies
        GLib.idle_add(Gtk.main_quit)

    threading.Thread(target=watch_sarah, daemon=True).start()
    Gtk.main()
    return 0
