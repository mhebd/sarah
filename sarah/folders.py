"""The user's own folders, opened with the default file manager."""

import os
from dataclasses import dataclass
from pathlib import Path

from sarah.outcome import open_uri


@dataclass(frozen=True)
class Folder:
    name: str  # what SARAH calls it
    path: str


# each name it may be called by: what SARAH calls it, and GLib's key
_NAMES = {
    said: (name, key)
    for name, key, *words in (
        ("Downloads", "DOWNLOAD", "downloads", "download"),
        ("Documents", "DOCUMENTS", "documents", "document"),
        ("Pictures", "PICTURES", "pictures", "picture"),
        ("Music", "MUSIC", "music"),
        ("Videos", "VIDEOS", "videos", "video"),
        ("Desktop", "DESKTOP", "desktop"),
        ("Home", "HOME", "home"),
    )
    for said in words
}


def _special_dir(key: str) -> str | None:
    from gi.repository import GLib

    if key == "HOME":
        return GLib.get_home_dir()
    return GLib.get_user_special_dir(getattr(GLib.UserDirectory, f"DIRECTORY_{key}"))


def _said(name: str) -> str:
    return " ".join(name.casefold().split())


def names() -> list[str]:
    """What SARAH calls the user's folders, each of which may be asked for by any of its names."""
    return sorted({label for label, _ in _NAMES.values()})


def is_folder_name(name: str) -> bool:
    """Whether `name` is one of the folders, whether or not there is one."""
    return _said(name) in _NAMES


def find(name: str, special=_special_dir, is_dir=os.path.isdir) -> Folder | None:
    """The folder meant by `name`, or None if it names none of these or there is no such folder."""
    known = _NAMES.get(_said(name))
    if known is None:
        return None
    label, key = known
    try:
        path = special(key)
        if not path or not is_dir(path):
            return None
        # a folder switched off in user-dirs.dirs points at home
        if key != "HOME" and Path(path) == Path(special("HOME") or "/"):
            return None
    except Exception:
        return None
    return Folder(label, path)


def open_folder(folder: Folder, launch=open_uri) -> bool:
    try:
        path = Path(folder.path)
        return path.is_dir() and bool(launch(path.as_uri()))
    except Exception:  # no handler for folders, or it would not start
        return False
