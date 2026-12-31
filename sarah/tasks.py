"""What SARAH can do. Each task has its own on/off switch in Settings."""

from dataclasses import dataclass

from sarah.config import Config


@dataclass(frozen=True)
class Task:
    key: str  # in [tasks] of the settings file
    label: str  # in the settings window
    off_reply: str = ""  # none for what SARAH does by herself: switched off, she says nothing


OPEN_APPS = Task("open_apps", "Open apps", "Opening apps is turned off")
MOVE_WINDOWS = Task("move_windows", "Move and switch windows", "Moving windows is turned off")
CLOSE_APPS = Task("close_apps", "Close apps", "Closing apps is turned off")
WINDOW_SIZE = Task("window_size", "Minimize and maximize", "Minimizing and maximizing is turned off")
SOUND = Task("sound", "Volume and media", "Volume and media is turned off")
DESKTOP = Task("desktop", "Screen and notifications", "Screen and notifications is turned off")
RADIOS = Task("radios", "Wi-Fi and Bluetooth", "Wi-Fi and Bluetooth is turned off")
ANSWERS = Task(
    "answers", "Time, battery, timers, sums and computer status",
    "Time, battery, timers, sums and computer status is turned off",
)
NOTES = Task("notes", "Notes and reminders", "Notes and reminders is turned off")
BATTERY_WARNING = Task("battery_warning", "Low battery warning")  # no command: she warns by herself
GUESS = Task("guess", "Guess misheard commands")  # no command: she asks, or acts, when a command was misheard
TASKS = (OPEN_APPS, MOVE_WINDOWS, CLOSE_APPS, WINDOW_SIZE, SOUND, DESKTOP, RADIOS, ANSWERS, NOTES, BATTERY_WARNING, GUESS)


def is_on(config: Config, task: Task) -> bool:
    return config.tasks.get(task.key, True)
