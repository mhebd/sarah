"""Websites, sums, notes, reminders and routines, from what was heard to what is done."""

import subprocess
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from sarah.apps import App
from sarah.audio import FRAME
from sarah.config import Config, load_config
from sarah.intent import parse
from sarah.notes import Notes
from sarah.reminders import Reminders
from sarah.timers import Timers
from test_assistant import CLAUDE, QUIET, TALK, WAKE, Fakes, Rig, Windows, command

SECOND = 13  # frames, a little over a second

SITES = {"YouTube": "https://www.youtube.com", "Google": "https://www.google.com", "Downloads": "https://d.example",
         "My Site": "https://mine.example"}
CHROME = App("google-chrome.desktop", "Google Chrome")
YOUTUBE_APP = App("youtube.desktop", "YouTube")
APPS = {"claude": CLAUDE, "google": CHROME, "google chrome": CHROME}


class Daily(Fakes):
    """Also the browser: it records the address."""

    def __init__(self, browser=True, **options):
        super().__init__(**options)
        self.browser = browser
        self.actions = replace(self.actions, open_website=self._open_website)

    def _open_website(self, address):
        self.calls.append(("website", address))
        return self.browser


def run(said, apps=APPS, config=None, fakes=None, **options):
    fakes = fakes or Daily()
    rig = command([f"Sarah {said}"], apps=apps, config=config or Config(websites=SITES), actions=fakes.actions, **options)
    return rig, fakes


@pytest.mark.parametrize(
    "said, address, name",
    [
        ("open YouTube", "https://www.youtube.com", "YouTube"),
        ("open you tube", "https://www.youtube.com", "YouTube"),
        ("open my YouTube please", "https://www.youtube.com", "YouTube"),
        ("open youtube website", "https://www.youtube.com", "YouTube"),
        ("open the Google site", "https://www.google.com", "Google"),
        ("open my site", "https://mine.example", "My Site"),
        # an app that only matches loosely comes after a website of exactly that name
        ("open Google", "https://www.google.com", "Google"),
    ],
)
def test_opens_a_website(said, address, name):
    rig, fakes = run(said)

    assert fakes.calls == [("website", address)] and rig.launched == []
    assert rig.said == rig.opened == [f"Opening {name}"]
    assert "youtube" not in " ".join(rig.events).casefold()


@pytest.mark.parametrize("apps, aliases", [
    ({"youtube": YOUTUBE_APP}, {}),
    ({"youtube": CHROME}, {"youtube": CHROME.id}),  # a nickname is as good as the name
])
def test_an_app_called_exactly_that_comes_first(apps, aliases):
    rig, fakes = run("open YouTube", apps=apps, config=Config(websites=SITES, aliases=aliases))
    assert fakes.calls == [] and rig.launched == list(apps.values())


def test_with_website_after_it_the_app_is_not_meant():
    rig, fakes = run("open YouTube website", apps={"youtube": YOUTUBE_APP})
    assert fakes.calls == [("website", "https://www.youtube.com")] and rig.launched == []


def test_a_folder_comes_before_a_website():
    rig, fakes = run("open Downloads")
    assert fakes.calls == [("open_folder", "Downloads")]


def test_a_website_that_is_not_there():
    rig, fakes = run("open nope website")
    assert rig.said == ["I couldn't find nope website"] and fakes.calls == [] and rig.launched == []


def test_a_website_that_does_not_open():
    rig, fakes = run("open YouTube", fakes=Daily(browser=False))
    assert rig.said == ["I couldn't open YouTube"] and rig.opened == []


def test_websites_belong_to_open_apps():
    rig, fakes = run("open YouTube", config=Config(websites=SITES, tasks={"open_apps": False}))
    assert rig.said == ["Opening apps is turned off"] and fakes.calls == []


@pytest.mark.parametrize("said", ["open YouTube on second workspace", "open youtube on secondary display"])
def test_a_website_is_not_placed(said):
    rig, fakes = run(said, windows=Windows())
    assert rig.said == ["I couldn't find youtube"] and fakes.calls == []


@pytest.mark.parametrize(
    "said, reply",
    [
        ("what is 15 percent of 2,400?", "15 percent of 2400 is 360"),
        ("what's 2.5 times 4", "2.5 times 4 is 10"),
        ("5 divided by 0", "You can't divide by zero"),
    ],
)
def test_a_sum_is_said(said, reply):
    rig, fakes = run(said)
    assert rig.said == [reply] and rig.opened == [] and fakes.calls == []  # an answer's popup is always shown
    assert "2400" not in " ".join(rig.events)


def test_sums_have_the_switch_of_time_and_timers():
    rig, _ = run("2 plus 2", config=Config(tasks={"answers": False}))
    assert rig.said == ["Time, battery, timers, sums and computer status is turned off"]


NOW = datetime(2026, 12, 30, 10, 0)


@pytest.fixture
def clock():
    return [NOW]


@pytest.fixture
def daily(tmp_path, clock):
    fakes = Daily()
    fakes.actions = replace(fakes.actions, reminders=Reminders(tmp_path / "reminders.json", lambda: clock[0]))
    return fakes


def test_a_reminder_is_set_and_said_back(daily):
    rig, _ = run("remind me at 5 PM to call Rahim.", fakes=daily)

    assert rig.said == rig.opened == ["I'll remind you today at 5:00 PM: call Rahim"]
    assert "Rahim" not in " ".join(rig.events)


@pytest.mark.parametrize(
    "said, reply",
    [
        ("remind me to call Rahim", "When should I remind you? Say at 5 PM, or in 20 minutes"),
        ("remind me every day at 9 to stretch", "I can't repeat a reminder yet"),
        ("what are my reminders", "There are no reminders"),
        ("cancel my reminders", "There are no reminders"),
    ],
)
def test_what_is_wrong_with_a_reminder_is_said(daily, said, reply):
    rig, _ = run(said, fakes=daily)
    assert rig.said == [reply] and rig.opened == []


def test_reminders_are_listed_and_cancelled(daily):
    run("remind me at 5 PM to call Rahim", fakes=daily)
    run("remind me tomorrow at 9 AM to pay the rent", fakes=daily)

    listed, _ = run("what are my reminders", fakes=daily)
    assert listed.said == ["Your reminders: today at 5:00 PM: call Rahim; tomorrow at 9:00 AM: pay the rent"]
    assert listed.opened == []  # an answer's popup is always shown
    last, _ = run("cancel the last reminder", fakes=daily)
    assert last.said == ["Cancelled the reminder for tomorrow at 9:00 AM: pay the rent"]
    cancelled, _ = run("cancel my reminders", fakes=daily)
    assert cancelled.said == cancelled.opened == ["The reminder is cancelled"]


@pytest.mark.parametrize(
    "said", ["remind me in 5 minutes to eat", "what are my reminders", "cancel my reminders"]
)
def test_reminders_have_the_notes_switch(daily, said):
    rig, _ = run(said, fakes=daily, config=Config(tasks={"notes": False}))
    assert rig.said == ["Notes and reminders is turned off"]
    assert daily.actions.reminders.upcoming().reply == "There are no reminders"


def test_a_reminder_that_is_due_is_announced_once(daily, clock):
    run("remind me in 5 minutes to eat", fakes=daily)
    rig = Rig([], actions=daily.actions).feed(*[QUIET] * SECOND)
    assert rig.reminded == [] and rig.chimes == 0
    clock[0] += timedelta(minutes=5)

    rig.feed(*[QUIET] * SECOND * 3)

    assert rig.reminded == [["Reminder: eat"]] and rig.chimes == 1 and rig.flushes == 1
    assert rig.said == [] and rig.assistant.state == "idle"


def test_a_reminder_due_while_a_command_is_taken_waits(daily, clock):
    run("remind me in 1 minute to eat", fakes=daily)
    rig = Rig(["Sarah open Claude"], actions=daily.actions).feed(WAKE)
    clock[0] += timedelta(minutes=2)
    rig.feed(*[TALK] * SECOND * 2)
    assert rig.reminded == []
    rig.feed(*[QUIET] * 10, *[QUIET] * SECOND)
    assert rig.said == ["Opening Claude"] and rig.reminded == [["Reminder: eat"]]


def test_reminders_and_timers_that_end_together_share_one_sound(daily, clock, tmp_path):
    now = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    timers.start(5)
    run("remind me in 1 minute to eat", fakes=daily)
    run("remind me in 2 minutes to sleep", fakes=daily)
    clock[0] += timedelta(minutes=30)
    now[0] += 10
    actions = replace(daily.actions, timers=timers)

    rig = Rig([], actions=actions, config=Config(tasks={"notes": False})).feed(*[QUIET] * SECOND)

    assert rig.chimes == 1 and rig.said == ["Your 5 second timer is done"]
    assert rig.reminded == [["Reminder for today at 10:01 AM: eat", "Reminder for today at 10:02 AM: sleep"]]


class Opener:
    """`gio open`, without opening anything."""

    def __init__(self):
        self.calls = []

    def __call__(self, argv, **options):
        self.calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)


@pytest.fixture
def noting(tmp_path):
    fakes = Daily()
    notes = Notes(tmp_path, lambda: NOW, run=Opener(), home=tmp_path)
    fakes.actions = replace(fakes.actions, notes=notes)
    return fakes


def written(fakes):
    path = fakes.actions.notes.path
    return path.read_text() if path.exists() else ""


def test_a_note_said_in_one_go(noting):
    rig, _ = run("take a note buy Milk and eggs.", fakes=noting)

    assert written(noting) == "- 2026-12-30 10:00: buy Milk and eggs\n"
    assert rig.said == rig.opened == ["Noted: buy Milk and eggs"]
    assert "Milk" not in " ".join(rig.events)


def test_the_notes_are_opened(noting):
    run("take a note x", fakes=noting)
    rig, _ = run("open my notes", fakes=noting)
    assert rig.said == rig.opened == ["Opening your notes"] and rig.launched == []
    assert noting.actions.notes._run.calls == [["gio", "open", str(noting.actions.notes.path)]]


def test_without_notes_there_is_nothing_to_open(noting):
    rig, _ = run("open my notes", fakes=noting)
    assert rig.said == ["There are no notes yet"] and rig.opened == []


@pytest.mark.parametrize("said", ["take a note buy milk", "take a note", "open my notes"])
def test_notes_have_their_switch(noting, said):
    rig, _ = run(said, fakes=noting, config=Config(tasks={"notes": False}))
    assert rig.said == ["Notes and reminders is turned off"] and rig.assistant.state == "idle"
    assert written(noting) == ""


class Dictation:
    """SARAH just after "take a note", waiting for the note."""

    def __init__(self, noting, heard="Buy milk and eggs.", **options):
        self.noting, self.clips = noting, []

        def transcribe_note(audio):
            self.clips.append(len(audio) // FRAME)
            return heard

        self.rig = Rig(["Sarah, take a note."], actions=noting.actions, transcribe_note=transcribe_note, **options)
        self.rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)

    def hear(self, *frames):
        self.rig.feed(*frames)
        return self


@pytest.mark.parametrize("said", ["make a note of this", "note this down", "take a note of that"])
def test_asking_for_a_note_of_this_waits_for_the_words(noting, said):
    rig = command([f"Sarah {said}"], actions=noting.actions)
    assert rig.said == ["Go ahead"] and rig.assistant.state == "dictating" and written(noting) == ""


def test_a_note_that_cannot_be_saved_is_kept_in_the_popup(noting):
    noting.actions.notes.path.mkdir()  # no file can be added to

    d = Dictation(noting, "Call the plumber about the tap.").hear(*[TALK] * 10, *[QUIET] * 25)
    one_go, _ = run("take a note buy milk", fakes=noting)

    assert d.rig.said == ["Go ahead", "I couldn't save the note"]  # the words are not read out
    assert d.rig.popups == ["I couldn't save the note: Call the plumber about the tap"]
    assert one_go.said == ["I couldn't save the note"]
    assert one_go.popups == ["I couldn't save the note: buy milk"]


def test_a_note_in_two_steps(noting):
    d = Dictation(noting)
    assert d.rig.said == ["Go ahead"] and d.rig.assistant.state == "dictating" and d.rig.flushes == 1

    d.hear(*[QUIET] * 40, *[TALK] * 20, *[QUIET] * 24)  # a moment to think, then nearly 2 s of quiet
    assert d.rig.assistant.state == "dictating" and written(noting) == ""
    d.hear(QUIET)

    assert written(noting) == "- 2026-12-30 10:00: Buy milk and eggs\n"
    assert d.rig.said == ["Go ahead", "Noted: Buy milk and eggs"]
    assert d.rig.assistant.state == "idle" and d.rig.flushes == 2
    assert d.clips == [12 + 20 + 25]  # about a second of the quiet before it
    assert len(d.rig.heard) == 1  # the note is not transcribed as a command
    assert "milk" not in " ".join(d.rig.events)


def test_a_pause_shorter_than_two_seconds_keeps_the_note_going(noting):
    d = Dictation(noting).hear(*[TALK] * 10, *[QUIET] * 20, *[TALK] * 10, *[QUIET] * 20)
    assert d.rig.assistant.state == "dictating"


def test_sarahs_own_go_ahead_is_not_part_of_the_note(noting):
    d = Dictation(noting).hear(*[TALK] * 4, *[QUIET] * 96)
    assert d.clips == [] and d.rig.said == ["Go ahead", "I didn't hear a note"]


@pytest.mark.parametrize("sounds", [[QUIET] * 100, [QUIET] * 20 + [TALK] * 2 + [QUIET] * 78])
def test_nothing_said_within_eight_seconds(noting, sounds):
    d = Dictation(noting).hear(*sounds[:99])
    assert d.rig.assistant.state == "dictating"
    d.hear(sounds[99])
    assert d.rig.said == ["Go ahead", "I didn't hear a note"] and d.rig.assistant.state == "idle"
    assert written(noting) == "" and d.clips == []


@pytest.mark.parametrize("gap", [2, 12])
def test_noises_apart_from_each_other_are_no_start_of_a_note(noting, gap):
    """Three knocks: the user, starting at six seconds, must still be heard to the end."""
    knocks = [*[QUIET] * 8, TALK, *[QUIET] * gap, TALK, *[QUIET] * gap, TALK]
    d = Dictation(noting).hear(*knocks, *[QUIET] * (75 - len(knocks)), *[TALK] * 20, *[QUIET] * 24)

    assert d.rig.assistant.state == "dictating" and d.clips == []
    d.hear(QUIET)
    assert d.rig.said[-1] == "Noted: Buy milk and eggs" and d.clips == [12 + 20 + 25]


@pytest.mark.parametrize("sounds", [[TALK] * 3, [TALK, TALK, QUIET, TALK], [TALK, QUIET, TALK, QUIET, TALK]])
def test_a_short_word_starts_a_note(noting, sounds):
    d = Dictation(noting, "Eggs.").hear(*[QUIET] * 10, *sounds, *[QUIET] * 25)
    assert d.rig.said[-1] == "Noted: Eggs"


def test_a_word_begun_just_as_the_wait_ends_is_not_cut_off(noting):
    d = Dictation(noting).hear(*[QUIET] * 98, TALK, QUIET, *[TALK] * 10, *[QUIET] * 25)
    assert d.rig.said[-1] == "Noted: Buy milk and eggs"


def test_a_note_started_late_is_still_taken(noting):
    d = Dictation(noting).hear(*[QUIET] * 95, *[TALK] * 20, *[QUIET] * 25)
    assert d.rig.said[-1] == "Noted: Buy milk and eggs"


def test_a_note_ends_after_a_minute(noting):
    d = Dictation(noting).hear(*[TALK] * 749)
    assert d.rig.assistant.state == "dictating"
    d.hear(TALK)
    assert d.rig.assistant.state == "idle" and d.rig.said[-1] == "Noted: Buy milk and eggs"
    assert d.clips == [746]  # a minute of audio at most


@pytest.mark.parametrize("heard", ["Never mind.", "nevermind", "Cancel.", "Sarah, cancel.", "Hey Sarah, never mind please"])
def test_a_note_can_be_dropped(noting, heard):
    d = Dictation(noting, heard).hear(*[TALK] * 10, *[QUIET] * 25)
    assert d.rig.said == ["Go ahead", "OK, no note"] and written(noting) == ""


@pytest.mark.parametrize(
    "heard", ["cancel the gym membership", "never mind the bill, pay it", "tell Sarah cancel", "take a note"]
)
def test_only_the_whole_note_drops_it(noting, heard):
    d = Dictation(noting, heard).hear(*[TALK] * 10, *[QUIET] * 25)
    assert written(noting) == f"- 2026-12-30 10:00: {heard}\n"


@pytest.mark.parametrize("heard", ["", " . ", "..."])
def test_sounds_without_words_are_no_note(noting, heard):
    d = Dictation(noting, heard).hear(*[TALK] * 10, *[QUIET] * 25)
    assert d.rig.said == ["Go ahead", "I didn't hear a note"] and written(noting) == ""


def test_nothing_is_announced_while_a_note_is_taken(noting, tmp_path, clock):
    reminders = Reminders(tmp_path / "reminders.json", lambda: clock[0])
    noting.actions = replace(noting.actions, reminders=reminders)
    run("remind me in 1 minute to eat", fakes=noting)
    d = Dictation(noting)
    clock[0] += timedelta(minutes=5)
    d.hear(*[TALK] * 30)
    assert d.rig.reminded == []
    d.hear(*[QUIET] * 25, *[QUIET] * SECOND)
    assert d.rig.reminded == [["Reminder for today at 10:01 AM: eat"]]


FILES = App("org.gnome.Nautilus.desktop", "Files")
ROUTINE_APPS = APPS | {"files": FILES}
WORK = ["open Claude on second workspace", "volume 30", "open YouTube"]


def routine(steps, said="start work", phrase="start work", apps=ROUTINE_APPS, fakes=None, tasks=None, other=None, **options):
    config = Config(websites=SITES, routines={phrase: steps, **(other or {})}, tasks=tasks or {})
    return run(said, apps=apps, config=config, fakes=fakes, **options)


def test_a_routine_does_its_steps_in_order_saying_only_that_it_starts():
    windows = Windows()
    order = []
    fakes = Daily()
    fakes.calls = order
    rig, _ = routine(WORK, fakes=fakes, windows=windows)

    assert rig.said == rig.opened == ["Starting start work"] and rig.popups == []
    assert rig.launched == [CLAUDE]
    assert order == [("volume", "", 30), ("website", "https://www.youtube.com")]
    assert windows.calls == [("new", CLAUDE.id, "Claude", {1, 2}, 2, None)]
    assert rig.assistant.state == "idle" and rig.flushes == 1
    assert "start work" not in " ".join(rig.events) and "running a routine" in rig.events


def test_the_problems_of_a_routine_are_said_at_the_end_each_once():
    fakes = Daily(browser=False)
    rig, _ = routine(
        ["close claude", "open YouTube", "open Gone", "close files", "open YouTube", "volume 30"],
        fakes=fakes, windows=Windows(), tasks={"close_apps": False},
    )

    assert rig.said == [
        "Starting start work", "Closing apps is turned off", "I couldn't open YouTube", "I skipped “open Gone”",
    ]
    assert ("volume", "", 30) in fakes.calls  # it goes on after a problem


def test_answers_in_a_routine_are_said(daily):
    rig, _ = routine(["2 plus 2", "what time is it", "what are my reminders", "mute"], fakes=daily)
    assert rig.said == ["Starting start work", "2 plus 2 is 4", "It's 3:45 PM", "There are no reminders"]


def test_timers_reminders_and_notes_are_set_without_a_word(daily, tmp_path):
    daily.actions = replace(daily.actions, notes=Notes(tmp_path, lambda: NOW, home=tmp_path))
    rig, _ = routine(["set a 10 minute timer", "remind me in 1 hour to stretch", "take a note began work"], fakes=daily)

    assert rig.said == ["Starting start work"] and ("start", 600) in daily.calls
    assert daily.actions.reminders.upcoming().reply == "Your reminders: today at 11:00 AM: stretch"
    assert written(daily) == "- 2026-12-30 10:00: began work\n"


def test_a_note_without_its_text_is_skipped_and_nothing_is_waited_for():
    rig, _ = routine(["take a note"])
    assert rig.said == ["Starting start work", "I skipped “take a note”"] and rig.assistant.state == "idle"


def test_a_routine_that_locks_the_screen_goes_on_listening():
    fakes = Daily()
    rig, _ = routine(["volume 30", "lock the screen"], fakes=fakes)
    assert fakes.calls[-1] == ("lock",) and rig.assistant.state == "idle" and rig.flushes == 1 and rig.resets == 1


@pytest.mark.parametrize(
    "later", ["maximize claude", "go to second workspace", "show desktop", "open files on second workspace",
              "move this window to third workspace"],
)
def test_a_window_is_waited_for_when_a_later_step_needs_it_there(later):
    windows = Windows()
    routine(["open Claude", later], windows=windows)
    assert windows.calls[0] == ("new", CLAUDE.id, "Claude", {1, 2}, None, None)


@pytest.mark.parametrize("steps", [["open Claude"], ["open Claude", "volume 30", "open files"]])
def test_no_window_is_waited_for_otherwise(steps):
    windows = Windows()
    routine(steps, windows=windows)
    assert windows.calls == []


def test_waiting_for_a_window_says_nothing_even_without_the_extension():
    rig, _ = routine(["open Claude", "mute"], windows=Windows(broken=True))
    assert rig.said == ["Starting start work"]
    rig, _ = routine(["open Claude", "maximize claude"], windows=Windows(problem="I couldn't find the window of Claude"))
    assert rig.said == ["Starting start work", "I couldn't find the window of Claude"]  # once, from the step


def test_the_phrase_of_a_routine_comes_before_a_command():
    """An app of that name may have been installed since it was saved."""
    fakes = Daily()
    rig, _ = routine(["mute"], said="open sesame", phrase="open sesame", apps={"sesame": CHROME}, fakes=fakes)
    assert rig.launched == [] and fakes.calls == [("volume", "mute", None)]


def test_a_routine_comes_before_a_correction():
    fakes = Daily()
    config = Config(routines={"mix work": ["mute"]}, corrections={"mix work": "next song"})
    run("mix work", config=config, fakes=fakes)
    assert fakes.calls == [("volume", "mute", None)]


def test_a_correction_may_lead_to_a_routine():
    fakes = Daily()
    config = Config(routines={"start work": ["volume 30"]}, corrections={"Mix work.": "start work"})
    rig, _ = run("mix work", config=config, fakes=fakes)
    assert rig.said == ["Starting start work"] and fakes.calls == [("volume", "", 30)]
    assert "using a correction" in rig.events


def test_a_correction_never_leads_to_a_routine_that_closes():
    config = Config(routines={"good night": ["close claude"]}, corrections={"mix night": "good night"})
    windows = Windows()
    rig, fakes = run("mix night", config=config, windows=windows)
    assert rig.popups == ["Heard: Sarah mix night"] and windows.calls == []


def test_a_correction_written_by_hand_never_cancels_reminders(daily):
    reminders = daily.actions.reminders
    reminders.add(reminders.read("remind me at 5 to eat"))
    routines = {"fresh start": ["cancel my reminders"]}
    for understand in ("cancel my reminders", "fresh start"):
        config = Config(routines=routines, corrections={"mix song": understand})

        d, _ = run("mix song", config=config, fakes=daily)

        assert d.said == [] and d.popups[0].startswith("Heard:")
        assert reminders.upcoming().reply.startswith("Your reminders: ")


def test_a_routine_written_by_the_user_may_close_apps():
    windows = Windows()
    rig, _ = routine(["close claude"], windows=windows)
    assert windows.calls == [("close", CLAUDE.id, "Claude", False)]


def test_an_unnamed_phrase_starts_nothing():
    fakes = Daily()
    rig = command(["start work"], config=Config(routines={"start work": ["mute"]}), actions=fakes.actions)
    assert fakes.calls == [] and rig.said == []


class Slow(Windows):
    """Every new window takes `seconds`, by a clock of its own; a shorter wait ends without it."""

    def __init__(self, seconds):
        super().__init__()
        self.seconds, self.now, self.waits = seconds, 0.0, []

    def place_new(self, app_id, name, before, workspace, display, wait=15.0):
        self.calls.append(("new", workspace))
        taken = min(self.seconds, wait)
        self.waits.append(taken)
        self.now += taken
        return None if taken >= self.seconds else f"I couldn't find the window of {name}"


GAVE_UP = "I stopped waiting for windows, so some were not moved"
FIVE_PLACED = ["open claude on second workspace"] * 5


def test_a_routine_waits_thirty_seconds_in_all_for_windows():
    windows = Slow(12)

    rig, _ = routine(FIVE_PLACED, windows=windows, clock=lambda: windows.now)

    assert windows.waits == [12, 12, 6]  # then no more waiting
    assert rig.launched == [CLAUDE] * 5  # the apps are still opened
    assert rig.said == ["Starting start work", GAVE_UP]


def test_waiting_for_a_later_step_counts_too_and_says_nothing_of_itself():
    windows = Slow(20)

    rig, _ = routine(["open claude", "open claude", "open claude", "maximize claude"], windows=windows,
                     clock=lambda: windows.now)

    assert windows.waits == [15, 15]  # the third is not waited for
    assert rig.said == ["Starting start work"] and len(rig.launched) == 3


def test_each_routine_has_its_thirty_seconds_and_a_command_is_not_limited():
    windows = Slow(16)
    config = Config(routines={"start work": FIVE_PLACED[:2]})

    rig = command(["Sarah start work"], config=config, windows=windows, clock=lambda: windows.now)
    rig.assistant._do(parse("sarah open claude on second workspace"))

    assert windows.waits == [15, 15, 15]


def test_open_google_still_opens_google_chrome_with_the_websites_sarah_starts_with():
    config = load_config(Path(__file__).resolve().parents[1] / "config.toml")
    chrome = App("google-chrome.desktop", "Google Chrome")

    rig, fakes = run("open Google", apps={"google": chrome}, config=config)  # the app matches loosely

    assert rig.launched == [chrome] and fakes.calls == []


def long_command(noting, *readings, note_readings=(), frames=None, config=Config(), **options):
    """The wake, then `frames`: by default 12 seconds of speech and then quiet."""
    heard = {"note": []}
    notes = list(note_readings)

    def transcribe_note(audio):
        heard["note"].append(len(audio) // FRAME)
        return notes.pop(0)

    rig = Rig(list(readings), actions=noting.actions, config=config, transcribe_note=transcribe_note, **options)
    rig.feed(WAKE, *([*[TALK] * 150, *[QUIET] * 30] if frames is None else frames))
    return rig, heard["note"]


def test_a_note_longer_than_a_command_is_taken_whole(noting):
    rig, unhinted = long_command(
        noting, "Sarah, take a note call the plumber", note_readings=["Sarah, take a note call the plumber on Friday."])

    assert rig.said == ["Noted: call the plumber on Friday"] and rig.assistant.state == "idle"
    assert written(noting).endswith(": call the plumber on Friday\n")
    # read once more, without the hint, from the start to 2 seconds after the last word
    assert len(rig.heard) == 1 and unhinted == [1 + 150 + 25]


def test_a_reminder_longer_than_a_command_is_taken_whole(noting, tmp_path, clock):
    noting.actions = replace(noting.actions, reminders=Reminders(tmp_path / "reminders.json", lambda: clock[0]))

    rig, unhinted = long_command(noting, "Sarah, remind me to call", "Sarah, remind me to call Rahim at 5 PM")

    assert rig.said == ["I'll remind you today at 5:00 PM: call Rahim"] and unhinted == []
    assert [len(audio) // FRAME for audio in rig.heard] == [101, 176]


def test_a_long_note_goes_on_over_pauses_shorter_than_two_seconds(noting):
    frames = [*[TALK] * 110, *[QUIET] * 20, *[TALK] * 40, *[QUIET] * 24]
    rig, unhinted = long_command(noting, "Sarah, take a note a", note_readings=["Sarah, take a note a b"], frames=frames)
    assert rig.said == [] and unhinted == []
    rig.feed(QUIET)
    assert rig.said == ["Noted: a b"] and unhinted == [1 + len(frames) + 1]


def test_a_long_note_ends_after_a_minute(noting):
    rig, unhinted = long_command(noting, "Sarah, take a note a", note_readings=["Sarah, take a note a b"],
                                 frames=[TALK] * 749)
    assert unhinted == []
    rig.feed(TALK)
    assert rig.said == ["Noted: a b"] and unhinted == [1 + 750]


def test_the_hint_is_used_where_the_words_without_it_are_no_note(noting):
    rig, unhinted = long_command(noting, "Sarah, take a note a", "Sarah, take a note a b",
                                 note_readings=["Zara takes note a b"])
    assert rig.said == ["Noted: a b"] and len(rig.heard) == 2 and len(unhinted) == 1


@pytest.mark.parametrize("said, config", [
    ("Sarah, open Claude", Config()),
    ("please take a note", Config()),  # no name
    ("Sarah, take a note a", Config(tasks={"notes": False})),
])
def test_anything_else_that_is_too_long_is_acted_on_at_once(noting, said, config):
    rig, unhinted = long_command(noting, said, frames=[TALK] * 100, config=config)
    assert rig.assistant.state == "idle" and len(rig.heard) == 1 and unhinted == []


def test_a_note_that_ends_before_the_limit_is_read_once(noting):
    rig, unhinted = long_command(noting, "Sarah, take a note a", frames=[*[TALK] * 80, *[QUIET] * 30])
    assert rig.said == ["Noted: a"] and len(rig.heard) == 1 and unhinted == []


def test_the_computer_status_in_a_routine_is_said_at_the_end():
    fakes = Daily()
    config = Config(routines={"report": ["how much space is left", "mute", "computer status"]})

    rig, _ = run("report", config=config, fakes=fakes)

    assert [call[0] for call in fakes.calls] == ["disk", "volume", "computer"]
    assert rig.said == [
        "Starting report", "120 gigabytes of 250 are free on the disk",
        "120 gigabytes of 250 are free on the disk. 6.2 gigabytes of 15.5 of memory are used, 9.3 are free",
    ]
