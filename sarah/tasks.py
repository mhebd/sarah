"""What SARAH can do. Each task has its own on/off switch in Settings."""

from dataclasses import dataclass

from sarah.config import Config


@dataclass(frozen=True)
class Task:
    key: str  # in [tasks] of the settings file
    label: str  # in the settings window
    off_reply: str


OPEN_APPS = Task("open_apps", "Open apps", "Opening apps is turned off")
MOVE_WINDOWS = Task("move_windows", "Move windows", "Moving windows is turned off")
CLOSE_APPS = Task("close_apps", "Close apps", "Closing apps is turned off")
WINDOW_SIZE = Task("window_size", "Minimize and maximize", "Minimizing and maximizing is turned off")
TASKS = (OPEN_APPS, MOVE_WINDOWS, CLOSE_APPS, WINDOW_SIZE)


def is_on(config: Config, task: Task) -> bool:
    return config.tasks.get(task.key, True)
