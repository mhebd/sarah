"""What the settings window shows and changes. No window code here."""

import os
from pathlib import Path

from sarah.apps import App, list_apps, match_app
from sarah.config import Config, ConfigError, load_config, save_settings
from sarah.intent import Refused, clean_name, correction, phrase
from sarah.wake import Voiceprint, VoiceprintError

LESS, MORE = 0.03, -0.05  # threshold_offset at the two ends of the sensitivity slider


def offset_for(position: float) -> float:
    return round(LESS + position * (MORE - LESS), 3)


def position_for(offset: float) -> float:
    return round(min(1.0, max(0.0, (offset - LESS) / (MORE - LESS))), 3)


class SettingsModel:
    def __init__(self, defaults_path: Path, user_path: Path, voiceprint_path: Path, apps=list_apps):
        self.defaults_path, self.user_path = defaults_path, user_path
        self.voiceprint_path = voiceprint_path
        self._apps = apps
        self.error: str | None = None

    def config(self) -> Config | None:
        try:
            config = load_config(self.defaults_path, self.user_path)
        except ConfigError as error:
            self.error = str(error)
            return None
        self.error = None
        return config

    def _current(self) -> Config:
        config = self.config()
        if config is None:
            raise ConfigError(self.error)
        return config

    def set(self, key: str, value) -> None:
        save_settings(self.user_path, {key: value})

    def set_task(self, key: str, on: bool) -> None:
        self.set("tasks", {**self._current().tasks, key: on})

    def add_alias(self, spoken: str, app_id: str) -> bool:
        spoken = " ".join(spoken.split()).casefold()
        if not clean_name(spoken) or not app_id:
            return False
        self.set("aliases", {**self._current().aliases, spoken: app_id})
        return True

    def remove_alias(self, spoken: str) -> None:
        aliases = dict(self._current().aliases)
        aliases.pop(spoken, None)
        self.set("aliases", aliases)

    def _correction(self, heard: str, understand: str) -> tuple[str, str]:
        """What would be saved, or `Refused` with the reason."""
        config = self._current()

        def is_app(name: str) -> bool:
            return match_app(name, self._apps(), config.aliases, config.match_cutoff, exact=True) is not None

        said, meant, _ = correction(heard, understand, is_app)
        return said, meant

    def check_correction(self, heard: str, understand: str) -> str | None:
        """Why this may not be taught, or None."""
        try:
            self._correction(heard, understand)
        except Refused as refused:
            return str(refused)
        return None

    def add_correction(self, heard: str, understand: str) -> None:
        said, meant = self._correction(heard, understand)
        kept = {old: to for old, to in self._current().corrections.items() if phrase(old) != said}
        self.set("corrections", {**kept, said: meant})

    def remove_correction(self, heard: str) -> None:
        corrections = dict(self._current().corrections)
        corrections.pop(heard, None)
        self.set("corrections", corrections)

    def corrections(self) -> list[tuple[str, str, str | None]]:
        """(what is heard, what is understood, why it is not used or None)."""
        return [
            (heard, meant, self.check_correction(heard, meant))
            for heard, meant in sorted(self._current().corrections.items())
        ]

    def app_choices(self) -> list[App]:
        return sorted(self._apps(), key=lambda app: app.name.casefold())

    def nicknames(self) -> list[tuple[str, str, str | None]]:
        """(what is said, app id, app name or None if not installed)."""
        names = {app.id: app.name for app in self._apps()}
        return [(said, app, names.get(app)) for said, app in sorted(self._current().aliases.items())]

    def reset(self) -> None:
        """Set a damaged user file aside; the defaults apply again."""
        if self.user_path.exists():
            os.replace(self.user_path, self.user_path.with_name(f"{self.user_path.name}.bak"))

    def problem(self) -> str | None:
        """Why SARAH could not start, if she could not."""
        if self.config() is None:
            return self.error
        try:
            Voiceprint.load(self.voiceprint_path)
        except VoiceprintError:
            return "SARAH has no usable voice training yet. Use Retrain my voice."
        return None


class Debouncer:
    """Run only the last of several calls made close together."""

    def __init__(self, delay_ms: int, schedule, unschedule):
        self._delay, self._schedule, self._unschedule = delay_ms, schedule, unschedule
        self._handle = self._action = None

    @property
    def pending(self) -> bool:
        return self._handle is not None

    def call(self, action) -> None:
        self.cancel()
        self._action = action
        self._handle = self._schedule(self._delay, self._fire)

    def _fire(self) -> None:
        action, self._action, self._handle = self._action, None, None
        if action:
            action()

    def flush(self) -> None:
        if self.pending:
            self._unschedule(self._handle)
            self._fire()

    def cancel(self) -> None:
        if self.pending:
            self._unschedule(self._handle)
        self._handle = self._action = None
