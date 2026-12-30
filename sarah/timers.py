"""Timers, kept as end times in a file so that they outlive a restart of SARAH."""

import json
import math
import os
import time
from pathlib import Path

from sarah.config import atomic_write
from sarah.outcome import Outcome

LONGEST_S = 24 * 60 * 60
FILE_NAME = "sarah-timers.json"
MOST_BYTES = 100_000  # far more than any real file
NONE = Outcome(False, "There is no timer")


def default_path() -> Path | None:
    """In the user's runtime folder; None, to keep timers in memory only, without one."""
    folder = os.environ.get("XDG_RUNTIME_DIR")
    return Path(folder) / FILE_NAME if folder else None


def _words(seconds: int, plural: bool = True) -> str:
    """"1 hour 30 minutes", or with `plural` off "1 hour 30 minute", as before "timer"."""
    parts = (("hour", seconds // 3600), ("minute", seconds % 3600 // 60), ("second", seconds % 60))
    return " ".join(f"{n} {unit}{'s' if plural and n != 1 else ''}" for unit, n in parts if n)


def _allowed(seconds) -> bool:
    return type(seconds) is int and 1 <= seconds <= LONGEST_S


def _load(path: Path | None) -> list[tuple[float, int]]:
    """(end, seconds) of each timer in the file; what cannot be understood is left out."""
    if path is None:
        return []
    try:
        with path.open("rb") as file:
            entries = json.loads(file.read(MOST_BYTES))["timers"]
        entries = list(entries)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return []
    timers = []
    for entry in entries:
        try:
            end, seconds = float(entry["end"]), entry["seconds"]
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        if math.isfinite(end) and _allowed(seconds):
            timers.append((end, seconds))
    return sorted(timers)


class Timers:
    """End times are wall-clock time, so one that ends while the computer sleeps is due on waking."""

    def __init__(self, path: Path | None = None, clock=time.time):
        self._path = path or default_path()
        self._clock = clock
        self._timers = _load(self._path)  # soonest first

    def _save(self) -> None:
        if self._path is None:
            return
        data = {"timers": [{"end": end, "seconds": seconds} for end, seconds in self._timers]}
        try:
            with atomic_write(self._path) as file:
                file.write(json.dumps(data).encode())
        except OSError:
            pass  # the timers still run until SARAH restarts

    def start(self, seconds: int) -> Outcome:
        if not _allowed(seconds):
            return Outcome(False, "A timer can be from 1 second to 24 hours")
        self._timers = sorted([*self._timers, (self._clock() + seconds, seconds)])
        self._save()
        return Outcome(True, f"Timer set for {_words(seconds)}")

    def cancel(self) -> Outcome:
        """Cancel every timer."""
        count, self._timers = len(self._timers), []
        if not count:
            return NONE
        self._save()
        return Outcome(True, "The timer is cancelled" if count == 1 else "All timers are cancelled")

    def left(self) -> Outcome:
        """How long the one ending first has to go."""
        now = self._clock()
        for end, _ in self._timers:
            if end > now:
                return Outcome(True, f"{_words(math.ceil(end - now))} left")
        return NONE

    def due(self) -> list[str]:
        """What to say for the timers that have ended, each only once. Cheap while none has."""
        if not self._timers or self._timers[0][0] > (now := self._clock()):
            return []
        ended = [seconds for end, seconds in self._timers if end <= now]
        self._timers = [timer for timer in self._timers if timer[0] > now]
        self._save()  # before they are announced, so that a restart does not repeat them
        return [f"Your {_words(seconds, plural=False)} timer is done" for seconds in ended]
