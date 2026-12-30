import os
import stat
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from sarah.folders import Folder
from sarah.notes import Notes, documents_folder, note_text
from sarah.outcome import Outcome

NOT_SAVED = Outcome(False, "I couldn't save the note")
LEADS_OUT = Outcome(False, "Your notes file leads out of your home folder, so I left it alone")


@pytest.mark.parametrize(
    "said, text",
    [
        ("take a note buy milk and eggs", "buy milk and eggs"),
        ("Take a note: Buy milk and eggs.", "Buy milk and eggs"),
        ("take a note, buy milk", "buy milk"),
        ("take a note that I owe Karim 50", "I owe Karim 50"),
        ("make a note that: the shop shuts at 9", "the shop shuts at 9"),
        ("make a note call mum", "call mum"),
        ("note down the code is 4411", "the code is 4411"),
        ("write down is it open on Friday?", "is it open on Friday?"),
        ("please take a note buy milk", "buy milk"),
        (", can you make a note buy milk", "buy milk"),
        ("take a note that's the one", "that's the one"),
        ("take a note for me, buy milk", "buy milk"),
        ("take a note please: buy milk", "buy milk"),
        ("take a note please call the bank", "please call the bank"),
        ("take a note", ""),
        ("Take a note.", ""),
        ("take a note please", ""),
        ("can you take a note for me", ""),
        ("write down:", ""),
        ("make a note that", ""),
        ("make a note of this", ""),
        ("take a note of that please", ""),
        ("take a note of it.", ""),
        ("note this down", ""),
        ("Can you note that down?", ""),
        ("write it down", ""),
        ("write down this", ""),
        ("note this down: the code is 4411", "the code is 4411"),
        ("make a note of this, call mum", "call mum"),
        ("make a note of this week's targets", "of this week's targets"),
        ("write down this is the last one", "this is the last one"),
    ],
)
def test_what_the_note_says(said, text):
    assert note_text(said) == text


@pytest.mark.parametrize(
    "said",
    ["", "open my notes", "take a notebook", "take a note-book", "note downloads", "I will take a note",
     "take a screenshot", "note", "write downward"],
)
def test_what_asks_for_no_note(said):
    assert note_text(said) is None


class Ran:
    def __init__(self, returncode=0, error=None):
        self.calls, self.returncode, self.error = [], returncode, error

    def __call__(self, argv, **options):
        self.calls.append((argv, options))
        if self.error:
            raise self.error
        return subprocess.CompletedProcess(argv, self.returncode)


@pytest.fixture
def home(tmp_path):
    (tmp_path / "home" / "Documents").mkdir(parents=True)
    return tmp_path / "home"


@pytest.fixture
def run():
    return Ran()


@pytest.fixture
def notes(home, run):
    return Notes(home / "Documents", now=lambda: datetime(2026, 12, 30, 14, 5), run=run, home=home)


def test_a_note_is_a_line_with_the_date_and_time(notes, home):
    assert notes.add("buy milk and eggs") == Outcome(True, "Noted: buy milk and eggs")
    assert notes.add("রহিম কে ফোন") == Outcome(True, "Noted: রহিম কে ফোন")

    assert (home / "Documents/SARAH notes.md").read_text() == (
        "- 2026-12-30 14:05: buy milk and eggs\n- 2026-12-30 14:05: রহিম কে ফোন\n"
    )


def test_the_file_is_the_users_only(notes):
    notes.add("secret")

    assert stat.S_IMODE(notes.path.stat().st_mode) == 0o600


def test_what_is_there_is_only_added_to(notes):
    notes.path.write_text("# Mine\nno newline at the end")
    notes.path.chmod(0o640)

    notes.add("new")

    assert notes.path.read_text() == "# Mine\nno newline at the end\n- 2026-12-30 14:05: new\n"
    assert stat.S_IMODE(notes.path.stat().st_mode) == 0o640  # the user's own choice


def test_a_note_stays_on_its_line(notes):
    assert notes.add(" one\ntwo\r\nthree\x00\x1b[31m\u2028four\udcff ") == Outcome(True, "Noted: one two three [31m four")
    assert notes.path.read_text() == "- 2026-12-30 14:05: one two three [31m four\n"


@pytest.mark.parametrize("text", ["", "  \n ", "\x07"])
def test_nothing_to_note(notes, text):
    assert notes.add(text) == Outcome(False, "I didn't hear a note")
    assert not notes.path.exists()


def test_a_link_within_home_is_followed(notes, home):
    (home / "elsewhere.md").write_text("old\n")
    notes.path.symlink_to(home / "elsewhere.md")

    assert notes.add("new").ok
    assert (home / "elsewhere.md").read_text() == "old\n- 2026-12-30 14:05: new\n"
    assert notes.path.is_symlink()


@pytest.mark.parametrize("exists", [True, False])
def test_a_link_out_of_home_is_left_alone(notes, tmp_path, run, exists):
    outside = tmp_path / "outside.md"
    if exists:
        outside.write_text("theirs\n")
    notes.path.symlink_to(outside)

    assert notes.add("new") == LEADS_OUT
    assert outside.exists() == exists
    assert not exists or outside.read_text() == "theirs\n"
    assert notes.open() == LEADS_OUT
    assert run.calls == []


def test_a_documents_folder_that_is_itself_a_link_is_the_users_choice(tmp_path, home, run):
    (tmp_path / "drive").mkdir()
    (home / "Linked").symlink_to(tmp_path / "drive")

    assert Notes(home / "Linked", run=run, home=home).add("x").ok
    assert (tmp_path / "drive/SARAH notes.md").exists()


def test_a_note_that_cannot_be_saved_is_said(home, run, notes):
    assert Notes(home / "gone", run=run, home=home).add("x") == NOT_SAVED
    notes.path.mkdir()
    assert notes.add("x") == NOT_SAVED


def test_a_pipe_in_its_place_does_not_hang(notes):
    os.mkfifo(notes.path)

    assert notes.add("x") == NOT_SAVED


def test_a_link_to_itself_is_said(notes):
    notes.path.symlink_to(notes.path)

    assert notes.add("x") == NOT_SAVED


def test_opening_with_the_default_app(notes, run):
    notes.add("x")

    assert notes.open() == Outcome(True, "Opening your notes")
    [(argv, options)] = run.calls
    assert argv == ["gio", "open", str(notes.path)]
    assert "shell" not in options and options["timeout"]


def test_no_notes_to_open_yet(notes, run):
    assert notes.open() == Outcome(False, "There are no notes yet")
    assert run.calls == []


@pytest.mark.parametrize(
    "ran", [Ran(returncode=1), Ran(error=OSError("no gio")), Ran(error=subprocess.TimeoutExpired("gio", 10))]
)
def test_notes_that_do_not_open_are_said(home, ran):
    notes = Notes(home / "Documents", run=ran, home=home)
    notes.add("x")

    assert notes.open() == Outcome(False, "I couldn't open your notes")


def test_the_documents_folder():
    assert documents_folder(find=lambda name: Folder("Documents", "/home/x/Papers")) == Path("/home/x/Papers")
    assert documents_folder(find=lambda name: None) == Path.home()


def test_without_a_folder_of_its_own_it_is_looked_for_each_time(home, run, monkeypatch):
    where = [home / "Documents", home]
    monkeypatch.setattr("sarah.notes.documents_folder", lambda: where.pop(0))
    notes = Notes(run=run, home=home)

    notes.add("one")
    notes.add("two")

    assert (home / "Documents/SARAH notes.md").exists() and (home / "SARAH notes.md").exists()
