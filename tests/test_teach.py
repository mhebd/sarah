"""The "Teach" button on a popup: started beside the listening, and nothing left behind."""

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from conftest import RealDesktop
from sarah.teach import ANSWER_S, LIMIT_S, PROJECT, TeachButton, settings_argv

POPUP = ["notify-send", "--app-name=SARAH", "--action=teach=Teach", "--", "SARAH", "Heard: mix song"]


class Process:
    """A waiting `notify-send`: it ends when the test says, or when it is asked to or killed."""

    stubborn = False  # takes no notice of being asked

    def __init__(self, argv, options):
        self.argv, self.options, self.returncode = argv, options, None
        self.asked = []
        self.killed = self.reaped = False
        self.limit = None
        self._ended, self._output = threading.Event(), ""

    def end(self, output="", code=0):
        self._output, self.returncode = output, code
        self._ended.set()

    def communicate(self, timeout=None):
        self.limit = timeout if self.limit is None else self.limit
        if not self._ended.wait(5 if timeout is None or timeout > 1 else timeout):
            raise subprocess.TimeoutExpired(self.argv, timeout)
        self.reaped = True
        return self._output, None

    def wait(self, timeout=None):
        if "settings" not in self.argv and not self._ended.wait(0.05):
            raise subprocess.TimeoutExpired(self.argv, timeout)
        self.reaped = True
        return 0

    def send_signal(self, number):
        self.asked.append(number)
        if not self.stubborn and self.returncode is None:
            self.end()

    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.end(code=-9)


class Rig:
    def __init__(self, **options):
        self.started, self.plain = [], []

        def spawn(argv, **kwargs):
            process = Process(argv, kwargs)
            self.started.append(process)
            if "settings" in argv:
                process.end()
            return process

        self.button = TeachButton(spawn=spawn, **options)

    def show(self, heard="mix song"):
        self.button.show(POPUP, heard, lambda: self.plain.append(heard))
        return self.started[-1]

    def finish(self):
        for thread in threading.enumerate():
            if thread.name.startswith("teach"):
                thread.join(5)
                assert not thread.is_alive()


def test_the_popup_is_waited_for_beside_the_listening():
    rig = Rig()
    popup = rig.show()  # returns at once, though nothing has ended it
    assert popup.argv == ["setpriv", "--pdeathsig=INT", "--", *POPUP]
    assert popup.options["stdout"] == subprocess.PIPE and popup.options["stderr"] == subprocess.DEVNULL
    assert not popup.options.get("shell") and popup.returncode is None and rig.plain == []
    rig.button.close()
    rig.finish()
    # asked as Ctrl+C asks, on which notify-send takes its popup away: no dead button stays
    assert popup.asked == [signal.SIGINT] and not popup.killed and popup.reaped


def test_one_that_will_not_end_is_killed():
    rig = Rig()
    popup = rig.show()
    popup.stubborn = True
    rig.button.close()
    rig.finish()
    assert popup.asked == [signal.SIGINT] and popup.killed and popup.reaped


def test_pressing_the_button_opens_settings_with_what_was_heard():
    rig = Rig()
    popup = rig.show("--help; $(x) \"mix\" <b>song</b>")
    popup.end("teach\n")
    rig.finish()
    settings = rig.started[1]
    assert settings.argv == [
        sys.executable, "-m", "sarah", "settings", "--teach=--help; $(x) \"mix\" <b>song</b>",
    ]
    assert settings.options["cwd"] == PROJECT and (PROJECT / "sarah" / "__main__.py").exists()
    assert not settings.options.get("shell") and settings.options["start_new_session"]
    for stream in ("stdin", "stdout", "stderr"):
        assert settings.options[stream] == subprocess.DEVNULL  # what was heard reaches no journal
    assert settings.reaped and popup.reaped  # no zombies
    assert rig.plain == []


def test_the_text_taken_is_limited():
    assert settings_argv("x" * 5000)[-1] == "--teach=" + "x" * 200


@pytest.mark.parametrize("output,code", [("", 0), ("default\n", 0), ("", -2)])
def test_a_popup_closed_without_the_button_does_nothing(output, code):
    rig = Rig()
    rig.show().end(output, code)
    rig.finish()
    assert len(rig.started) == 1 and rig.plain == []


def test_an_older_notify_send_gets_the_plain_popup():
    rig = Rig()
    rig.show().end(code=1)  # "Unknown option --action"
    rig.finish()
    assert rig.plain == ["mix song"]


def test_without_the_program_the_plain_popup_is_shown():
    plain = []

    def spawn(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    button = TeachButton(spawn=spawn)
    button.show(POPUP, "mix song", lambda: plain.append(True))
    button.close()
    assert plain == [True]


def test_settings_that_cannot_be_started_harm_nothing():
    popup = Process([], {})

    def spawn(argv, **kwargs):
        if "settings" in argv:
            raise PermissionError(argv[0])
        return popup

    button = TeachButton(spawn=spawn)
    button.show(POPUP, "mix song", lambda: None)
    popup.end("teach\n")
    for thread in threading.enumerate():
        if thread.name.startswith("teach"):
            thread.join(5)
            assert not thread.is_alive()


def test_only_the_newest_popup_has_a_live_button():
    rig = Rig()
    first = rig.show("one")
    second = rig.show("two")
    assert first.asked and not second.asked and second.returncode is None
    second.end("teach\n")
    rig.finish()
    assert [process.argv[-1] for process in rig.started[2:]] == ["--teach=two"]
    assert first.reaped and rig.plain == []


def test_a_popup_never_waits_longer_than_ten_minutes():
    assert LIMIT_S == 600
    rig = Rig(limit_s=0.05)
    popup = rig.show()
    rig.finish()
    assert popup.limit == 0.05 and popup.asked == [signal.SIGINT] and popup.reaped and rig.plain == []


@pytest.mark.parametrize("ending", [signal.SIGTERM, signal.SIGKILL])
def test_the_popup_ends_when_sarah_does_however_she_ends(ending):
    """systemd stops only SARAH's main process, and she gets no chance to tidy up."""
    script = (
        "import time\n"
        "from sarah.teach import TeachButton\n"
        "button = TeachButton()\n"
        "button.show(['env', '--default-signal=INT', 'sleep', '30'], 'x', lambda: None)\n"
        "print(button._waiting.pid, flush=True)\n"
        "time.sleep(30)\n"
    )
    sarah = subprocess.Popen([sys.executable, "-c", script], cwd=PROJECT, stdout=subprocess.PIPE, text=True)
    try:
        popup = int(sarah.stdout.readline())
        status = Path(f"/proc/{popup}/cmdline")
        until = time.monotonic() + 5
        while not status.read_bytes().startswith(b"sleep\0") and time.monotonic() < until:
            time.sleep(0.01)
        sarah.send_signal(ending)
        sarah.wait(5)
        while _running(popup) and time.monotonic() < until + 5:
            time.sleep(0.01)
        assert not _running(popup)
    finally:
        sarah.kill()
        sarah.wait()


def _running(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


@pytest.mark.parametrize(
    "reach",
    [
        lambda: TeachButton().show(POPUP, "x", lambda: None),
        lambda: subprocess.Popen(settings_argv("x")),
    ],
)
def test_the_real_popup_and_window_are_out_of_reach_of_tests(reach):
    with pytest.raises(RealDesktop):
        reach()


def test_yes_is_handed_to_the_caller_from_the_waiting_thread():
    rig = Rig()
    answered = []
    rig.button.show(POPUP, "mix song", lambda: rig.plain.append(1), yes=lambda: answered.append(threading.current_thread().name))
    rig.started[-1].end("yes\n")
    rig.finish()
    assert answered == ["teach"] and rig.plain == [] and len(rig.started) == 1  # no settings window


def test_yes_without_a_yes_function_does_nothing():
    rig = Rig()
    rig.show().end("yes\n")
    rig.finish()
    assert len(rig.started) == 1 and rig.plain == []


@pytest.mark.parametrize("output,code", [("", 0), ("", -2)])
def test_a_popup_closed_or_timed_out_does_not_answer_yes(output, code):
    answered = []
    rig = Rig()
    rig.button.show(POPUP, "mix song", lambda: None, yes=lambda: answered.append(1))
    rig.started[-1].end(output, code)
    rig.finish()
    assert answered == []


def test_a_question_waits_for_answer_s_and_a_plain_popup_for_the_usual_limit():
    rig = Rig()
    rig.button.show(POPUP, "mix song", lambda: None, yes=lambda: None)
    question = rig.started[-1]
    rig.button.close()
    rig.show()
    plain = rig.started[-1]
    rig.button.close()
    rig.finish()
    assert question.limit == ANSWER_S == 60 and plain.limit == LIMIT_S


def test_a_question_is_taken_away_by_close_question_and_a_plain_popup_is_not():
    rig = Rig()
    rig.button.show(POPUP, "mix song", lambda: None, yes=lambda: None)
    question = rig.started[-1]
    rig.button.close_question()
    assert question.asked == [signal.SIGINT] and question.reaped
    plain = rig.show()
    rig.button.close_question()
    assert plain.asked == [] and plain.returncode is None
    rig.button.close()
    rig.finish()
