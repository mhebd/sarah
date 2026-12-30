import dataclasses

import pytest

from sarah.outcome import Outcome


def test_outcome_says_whether_it_worked_and_what_to_tell():
    outcome = Outcome(True, "Muted")

    assert (outcome.ok, outcome.reply) == (True, "Muted")
    with pytest.raises(dataclasses.FrozenInstanceError):
        outcome.reply = "other"
