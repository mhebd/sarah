"""Install and switch on SARAH's GNOME Shell extension, which moves windows."""

import os
import shutil
from pathlib import Path

UUID = "sarah-windows@mhebd.github.io"
SYSTEM_DIR = Path("/usr/share/gnome-shell/extensions")  # where the .deb puts it


def _shell_settings():
    """GNOME Shell's settings, or None on a desktop without it."""
    from gi.repository import Gio

    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup("org.gnome.shell", True) is None:
        return None
    return Gio.Settings.new("org.gnome.shell")


def install(project: Path, system: Path | None = None, settings=...) -> str:
    """Make GNOME load the extension at the next login. Returns what to tell the user."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    own = data / "gnome-shell/extensions" / UUID
    source = project / "extension"  # a source folder has it, the package does not
    if source.is_dir():
        shutil.copytree(source, own, dirs_exist_ok=True)  # GNOME prefers this over a packaged one
    elif ((system or SYSTEM_DIR) / UUID).is_dir():
        shutil.rmtree(own, ignore_errors=True)
    else:
        return "SARAH's window extension is missing, so windows cannot be moved."
    if settings is ...:
        settings = _shell_settings()
    if settings is None:
        return "This desktop is not GNOME, so windows cannot be moved."
    enabled = settings.get_strv("enabled-extensions")
    if UUID not in enabled:
        settings.set_strv("enabled-extensions", [*enabled, UUID])
    disabled = settings.get_strv("disabled-extensions")
    if UUID in disabled:
        settings.set_strv("disabled-extensions", [u for u in disabled if u != UUID])
    return "Log out and in once so that GNOME loads SARAH's window extension."
