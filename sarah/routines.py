"""The rules for a routine, a phrase of the user's own that stands for several commands.

Used when one is saved and again when it is run, as the settings file can be edited by hand
and apps can be removed.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from sarah.apps import SETTINGS_APP, App, can_be_heard
from sarah.folders import is_folder_name
from sarah.intent import (
    MAX_TEACH,
    THIS_WINDOW,
    WAKE_NAMES,
    Parsed,
    Refused,
    check_harmless,
    has_wake_name,
    is_command,
    is_settings_request,
    parse,
    phrase,
)
from sarah.websites import asks_for_website, find_website

MAX_STEPS = 10
MAX_PHRASE = 100  # characters
# the kinds of command whose name is looked for. Any other kind needs nothing to be there.
_NAMED = frozenset({"open", "close", "minimize", "maximize", "restore", "shrink", "move", "tile", "switch"})
_EXACT = frozenset({"close", "switch"})  # no near miss is taken for these, as in the assistant
_ON_A_WINDOW = _NAMED - {"open", "switch"}
_LEADING_NAME = re.compile(rf"^\W*(?:hey\W+)?(?:{'|'.join(sorted(WAKE_NAMES))})(?![\w'])", re.IGNORECASE)

FindApp = Callable[[str, bool], App | None]  # by name; True: no near misses
Routines = Mapping[str, Sequence[str]]  # as [routines] in the settings file


class BadStep(Refused):
    """One command of a routine cannot be used. `line` is counted from 1, blank lines too."""

    def __init__(self, line: int, step: str, reason: str):
        super().__init__(f"Line {line}, “{step}”: {reason}")
        self.line = line


@dataclass(frozen=True)
class Step:
    said: str  # as the user wrote it
    command: Parsed


@dataclass(frozen=True)
class Routine:
    name: str  # the phrase, as it is heard
    steps: tuple[Step, ...]  # those that can be used now, in order
    skipped: tuple[tuple[str, str], ...] = ()  # (the command, why it cannot be used), for the rest

    @property
    def kinds(self) -> set[str]:
        return {step.command.kind for step in self.steps}


def _as_heard(typed: str) -> str:
    """Typed words as if they had been said after her name, which need not be typed."""
    return "sarah " + _LEADING_NAME.sub("", typed, count=1)


def _key(typed: str) -> str:
    return phrase(_as_heard(typed))


def _is_there(command: Parsed, find_app: FindApp, websites: Mapping[str, str], exact: bool) -> bool:
    """Whether what the command names is there to be opened or acted on."""
    name = command.name
    if is_settings_request(name):
        return True
    if command.kind != "open":
        return name in THIS_WINDOW or find_app(name, exact) is not None
    if not (command.workspace or command.display):  # folders and websites are never placed
        if find_website(name, websites):
            return True
        if asks_for_website(name):
            return False
        if is_folder_name(name.removeprefix("my ").removesuffix(" folder")):
            return True
    return find_app(name, exact) is not None


def _does_something(command: Parsed, find_app: FindApp, websites: Mapping[str, str]) -> bool:
    """Whether SARAH already does something for this, so it is not free to be a routine."""
    if not is_command(command, lambda name: find_app(name, True) is not None):
        return False
    return command.kind not in _NAMED or _is_there(command, find_app, websites, exact=True)


def _is_fixed(command: Parsed) -> bool:
    """A command that means the same whatever is installed, such as "mute"."""
    return is_command(command, lambda name: False) and (command.kind not in _NAMED or command.name in THIS_WINDOW)


def _phrase(typed: str, find_app: FindApp, websites: Mapping[str, str], new: bool = False) -> str:
    """The phrase to watch for, or `Refused`.

    A `new` one may not be anything SARAH already does. One already saved stays the user's own,
    even if an app of that name is installed later; only a fixed command is not given up to it.
    """
    rest = _LEADING_NAME.sub("", typed, count=1)
    if has_wake_name(rest):
        raise Refused("Leave “Sarah” out of the phrase.")
    if not can_be_heard(rest):
        raise Refused("Type the phrase in English; SARAH only hears English.")
    said = _key(typed)
    if not said:
        raise Refused("Type what you will say, such as “start work”.")
    if len(said) > MAX_PHRASE:
        raise Refused("That phrase is too long.")
    command = parse(_as_heard(said))
    if _does_something(command, find_app, websites) if new else _is_fixed(command):
        raise Refused(f"“{said}” already does something. Choose another phrase.")
    return said


def _opens_page(command: Parsed, find_app: FindApp, websites: Mapping[str, str]) -> bool:
    """Whether it opens a website or a folder, whose window SARAH cannot tell."""
    if command.kind != "open" or command.workspace or command.display:
        return False
    name = command.name
    if asks_for_website(name):
        return True
    short = name.removeprefix("my ")
    page = is_folder_name(short.removesuffix(" folder")) or find_website(name, websites) or find_website(short, websites)
    if not page:
        return False
    app = find_app(name, True) or find_app(short, True)
    return app is None or app.name.casefold() not in (name, short)  # an app of that very name comes first


class _InUse:
    """Whether "this window" still means something after the steps so far."""

    def __init__(self, find_app: FindApp, websites: Mapping[str, str]):
        self._find_app, self._websites = find_app, websites
        self._lost = False  # a website or folder has opened since an app was last named

    def check(self, line: int, step: Step) -> Step:
        """The step, or `BadStep` if it would act on whatever was in use before."""
        command = step.command
        if self._lost and command.kind in _ON_A_WINDOW and command.name in THIS_WINDOW:
            raise BadStep(line, step.said, "say which app, as a website or folder is opened before it.")
        if _opens_page(command, self._find_app, self._websites):
            self._lost = True
        elif command.kind in ("open", "switch"):
            self._lost = False
        return step


def _numbered(lines: Sequence[str]) -> list[tuple[int, str]]:
    """The commands among the lines, with their line numbers, or `Refused` for too few or many."""
    steps = [(number, line.strip()) for number, line in enumerate(lines, 1) if line.strip()]
    if not steps:
        raise Refused("Add at least one command, one on each line.")
    if len(steps) > MAX_STEPS:
        raise Refused(f"A routine can have at most {MAX_STEPS} commands.")
    return steps


def _step(line: int, said: str, phrases: set[str], find_app: FindApp, websites: Mapping[str, str]) -> Step:
    def bad(reason: str) -> BadStep:
        return BadStep(line, said, reason)

    if len(said) > MAX_TEACH:
        raise BadStep(line, f"{said[:30]}…", "that command is too long.")
    command = parse(_as_heard(said))
    if _key(said) in phrases and not _does_something(command, find_app, websites):
        raise bad("a routine cannot run another routine.")
    if not is_command(command, lambda name: find_app(name, True) is not None):
        raise bad("not a command. Write it as you would say it.")
    # a note with no text would wait to be spoken to in the middle of the routine
    if command.kind == "note" and not command.name:
        raise bad("write the text of the note after it.")
    if command.kind in _NAMED:
        app = None
        if command.name and command.name not in THIS_WINDOW:
            app = find_app(command.name, command.kind in _EXACT)
        if is_settings_request(command.name) or (app and app.id == SETTINGS_APP.id):
            raise bad("SARAH Settings cannot be part of a routine.")
        if not _is_there(command, find_app, websites, exact=command.kind in _EXACT):
            sought = "app, folder or website" if command.kind == "open" else "app"
            raise bad(f"there is no {sought} called “{command.name}”.")
    return Step(said, command)


def check_routine(
    said: str, lines: Sequence[str], routines: Routines, find_app: FindApp, websites: Mapping[str, str],
    replaces: str | None = None,
) -> tuple[str, list[str]]:
    """The phrase and commands to save, or `Refused` with the reason (`BadStep` for a command).

    `routines` are those saved already; `replaces` is the one being edited, if any.
    """
    others = {name for name in routines if name != replaces}
    new = replaces is None or _key(replaces) != _key(said)  # an edit may keep its phrase
    said = _phrase(said, find_app, websites, new)
    taken = {_key(name) for name in others}
    if said in taken:
        raise Refused(f"There is already a routine for “{said}”. Edit that one.")
    steps = _numbered(lines)
    in_use = _InUse(find_app, websites)
    for line, step in steps:
        in_use.check(line, _step(line, step, taken | {said}, find_app, websites))
    return said, [step for _, step in steps]


def load_routine(
    name: str, lines: Sequence[str], routines: Routines, find_app: FindApp, websites: Mapping[str, str],
) -> Routine:
    """A saved routine, ready to run. `Refused` if it is not used at all."""
    said = _phrase(name, find_app, websites)
    phrases = {_key(other) for other in routines} | {said}
    steps, skipped = [], []
    in_use = _InUse(find_app, websites)
    for line, step in _numbered(lines):
        try:
            steps.append(in_use.check(line, _step(line, step, phrases, find_app, websites)))
        except BadStep as bad:
            skipped.append((step, str(bad)))
    return Routine(said, tuple(steps), tuple(skipped))


def find_routine(
    heard: str, routines: Routines, find_app: FindApp, websites: Mapping[str, str],
) -> Routine | None:
    """The routine whose whole phrase was said after her name, or None."""
    said = phrase(heard)
    if not said:
        return None
    for name, lines in routines.items():
        if _key(name) == said:
            try:
                return load_routine(name, lines, routines, find_app, websites)
            except Refused:  # the file can be edited by hand
                pass
    return None


def correction_to_routine(
    heard: str, understand: str, routines: Routines, find_app: FindApp, websites: Mapping[str, str],
) -> tuple[str, Routine] | None:
    """The rule for a correction that leads to a routine, when saving and when using one.

    None if `understand` is no routine's phrase. Otherwise the phrase to watch for and the
    routine, or `Refused`.
    """
    routine = find_routine(_as_heard(understand), routines, find_app, websites)
    if routine is None:
        return None
    said = phrase(heard)
    if not said:
        raise Refused("Type what SARAH hears.")
    command = parse(_as_heard(said))
    if is_command(command, lambda name: find_app(name, True) is not None) or find_routine(
        _as_heard(said), routines, find_app, websites
    ):
        raise Refused("SARAH already understands that.")
    check_harmless(routine.kinds)
    return said, routine
