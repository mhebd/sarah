import dataclasses
import subprocess

import pytest

from sarah.outcome import Outcome, open_uri


def test_outcome_says_whether_it_worked_and_what_to_tell():
    outcome = Outcome(True, "Muted")

    assert (outcome.ok, outcome.reply) == (True, "Muted")
    with pytest.raises(dataclasses.FrozenInstanceError):
        outcome.reply = "other"


@pytest.mark.parametrize("code,opened", [(0, True), (1, False)])
def test_opening_is_quiet_as_what_is_printed_is_logged(code, opened):
    ran = []

    def run(argv, **options):
        ran.append((argv, options))
        return subprocess.CompletedProcess(argv, code)

    assert open_uri("https://example.com/?q=private", run=run) is opened
    [(argv, options)] = ran
    assert argv == ["gio", "open", "https://example.com/?q=private"]
    assert options["stdout"] == options["stderr"] == options["stdin"] == subprocess.DEVNULL
