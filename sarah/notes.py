"""Notes the user asks for, added to one file in their Documents folder."""

import os
import re
import stat
import subprocess
import unicodedata
from datetime import datetime
from pathlib import Path

from sarah import folders
from sarah.outcome import Outcome, open_uri

FILE_NAME = "SARAH notes.md"
NOT_HEARD = Outcome(False, "I didn't hear a note")
NOT_SAVED = Outcome(False, "I couldn't save the note")
LEADS_OUT = Outcome(False, "Your notes file leads out of your home folder, so I left it alone")
NONE = Outcome(False, "There are no notes yet")
NOT_OPENED = Outcome(False, "I couldn't open your notes")

_REQUEST = re.compile(
    r"\W*(?:(?:please|can you|could you|hey)\b\W*)*(?:take a note|make a note|(?:note|write) (?:(?:this|that|it) )?down)(?![\w'’-])(.*)",
    re.IGNORECASE | re.DOTALL,
)
_BEFORE = " ,.:;!?-—–"
_POLITE = r"(?:please|for me)(?=\s*(?:[,.:!?]|$))"  # only when set apart: "please call the bank" is a note
# "a note of this" with nothing more means what is about to be said
_THIS = r"(?:of )?(?:this|that|it)(?=\s*(?:(?:please|for me)\s*)?(?:[,.:!?]|$))"


def note_text(said: str) -> str | None:
    """The note in the words after "Sarah": "" when only the request was said, None if it is no request."""
    asked = _REQUEST.match(said)
    if not asked:
        return None
    text = asked[1].lstrip(_BEFORE)
    for filler in (_POLITE, _THIS, r"that(?![\w'’])", _POLITE):
        text = re.sub(rf"^{filler}", "", text, flags=re.IGNORECASE).lstrip(_BEFORE)
    return text.rstrip(" .,;:")


def documents_folder(find=folders.find) -> Path:
    """The user's Documents folder, or their home without one."""
    found = find("documents")
    return Path(found.path) if found else Path.home()


def _one_line(text: str) -> str:
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") else c for c in text)
    return " ".join(text.split())


def _append(path: Path, line: str) -> None:
    """Add a line at the end of a file, made readable by the user only if it is new."""
    # without waiting: opening a pipe would otherwise never return
    descriptor = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(descriptor, "r+b", buffering=0) as file:
        found = os.fstat(descriptor)
        if not stat.S_ISREG(found.st_mode):
            raise OSError("not a file")
        if found.st_size and os.pread(descriptor, 1, found.st_size - 1) != b"\n":
            line = "\n" + line
        data = line.encode()
        while data:
            data = data[file.write(data) :]


class Notes:
    def __init__(self, folder: Path | None = None, now=datetime.now, run=subprocess.run, home: Path | None = None):
        """Without `folder`, the Documents folder as it is at the time."""
        self._folder = folder
        self._now = now
        self._run = run
        self._home = home or Path.home()

    @property
    def path(self) -> Path:
        return (self._folder or documents_folder()) / FILE_NAME

    def _target(self) -> Path | None:
        """The file to use; None when it is a link to somewhere outside the home folder."""
        path = self.path
        if not path.is_symlink():
            return path
        target = Path(os.path.realpath(path))
        return target if target.is_relative_to(os.path.realpath(self._home)) else None

    def add(self, text: str) -> Outcome:
        text = _one_line(text)
        if not text:
            return NOT_HEARD
        try:
            target = self._target()
            if target is None:
                return LEADS_OUT
            _append(target, f"- {self._now():%Y-%m-%d %H:%M}: {text}\n")
        except OSError:
            return NOT_SAVED
        return Outcome(True, f"Noted: {text}")

    def open(self) -> Outcome:
        """Open the notes with the default app."""
        try:
            if self._target() is None:
                return LEADS_OUT
            path = self.path
            if not path.is_file():
                return NONE
            opened = open_uri(str(path), run=self._run)
        except (OSError, subprocess.TimeoutExpired):
            return NOT_OPENED
        return Outcome(True, "Opening your notes") if opened else NOT_OPENED
