"""SARAH's side of the tray icon: start it, and hear what it reports.

The icon runs in its own process because it needs GTK 3 and the settings window
uses GTK 4. It ends when this process closes its input, or dies.
"""

import subprocess
import sys
import threading
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


class Tray:
    def __init__(self, spawn=subprocess.Popen):
        self._spawn = spawn
        self._process = None
        self._shown = threading.Event()
        self.off = False  # "Turn SARAH off" was chosen

    @property
    def shown(self) -> bool:
        return self._shown.is_set()

    def start(self) -> None:
        try:
            self._process = self._spawn(
                [sys.executable, "-m", "sarah", "tray"],
                cwd=PROJECT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            )
        except OSError:
            return  # no icon; SARAH still listens, with the desktop's icon visible
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            for line in self._process.stdout:
                word = line.strip()
                if word == "shown":
                    self._shown.set()
                elif word == "hidden":
                    self._shown.clear()
                elif word == "off":
                    self.off = True
        finally:
            self._shown.clear()  # it has ended, so it shows nothing

    def wait_shown(self, timeout: float) -> bool:
        return self._process is not None and self._shown.wait(timeout)

    def close(self) -> None:
        if self._process is None:
            return
        try:
            self._process.stdin.close()
            self._process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._process.kill()
        except OSError:
            pass
