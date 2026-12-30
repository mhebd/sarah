"""List, match and launch the apps in the desktop menu."""

import re
import subprocess
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from sarah.intent import clean_name

FILLERS = {"app", "application", "desktop"}
MARGIN = 0.05


@dataclass(frozen=True)
class App:
    id: str
    name: str


# the menu entry that `install-service` writes
SETTINGS_APP = App("org.sarah.Settings.desktop", "SARAH Settings")


def list_apps() -> list[App]:
    from gi.repository import Gio

    return [
        App(info.get_id(), info.get_display_name())
        for info in Gio.AppInfo.get_all()
        if info.should_show() and info.get_id()
    ]


def _normalise(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text.casefold()).strip()


def spoken_name(text: str) -> str:
    """A name as it is compared with what was heard: no capitals, punctuation, "the" or "please"."""
    return clean_name(_normalise(text))


def can_be_heard(text: str) -> bool:
    """Whether SARAH could ever hear this: she hears English only."""
    return all(unicodedata.name(c, "").startswith("LATIN") for c in text if c.isalpha())


def match_app(
    spoken: str, apps: list[App], aliases: dict[str, str], cutoff: float, exact: bool = False
) -> App | None:
    """The one app meant by `spoken`, or None when unsure. `exact` takes no near misses, only a name or part of it."""
    said = _normalise(spoken)
    trimmed = " ".join(word for word in said.split() if word not in FILLERS)
    variants = [v for v in dict.fromkeys([said, trimmed]) if v]
    if not variants:
        return None

    named = sorted(((_normalise(app.name), app) for app in apps), key=lambda pair: pair[1].id)
    # a nickname loses the same words as what was heard, or it could never match
    alias_ids = {spoken_name(key): target for key, target in aliases.items()}

    for variant in variants:
        if variant in alias_ids:
            return next((app for _, app in named if app.id == alias_ids[variant]), None)
        for name, app in named:
            if name == variant:
                return app
        for name, app in named:
            if name.replace(" ", "") == variant.replace(" ", ""):
                return app
        for name, app in named:  # "file" means Files, not File Roller
            if name == f"{variant}s" or variant == f"{name}s":
                return app

    for variant in variants:
        words = set(variant.split())
        hits = [app for name, app in named if words <= set(name.split())]
        if hits:
            return hits[0] if len(hits) == 1 else None

    if exact:
        return None
    scores = sorted(
        ((max(SequenceMatcher(None, v, name).ratio() for v in variants), app) for name, app in named),
        key=lambda pair: pair[0],
        reverse=True,
    )
    if not scores or scores[0][0] < cutoff:
        return None
    if len(scores) > 1 and scores[0][0] - scores[1][0] < MARGIN:
        return None
    return scores[0][1]


def launch(app: App, run=subprocess.run) -> bool:
    try:
        result = run(
            ["gtk-launch", app.id],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0
