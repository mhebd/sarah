"""Turn transcribed speech into a command."""

import re
from dataclasses import dataclass
from typing import Literal

WAKE_NAMES = {"sarah", "sara", "serah"}
VERBS = {"open", "launch", "start"}
OWN_NAMES = WAKE_NAMES | {f"{name}'s" for name in WAKE_NAMES}


@dataclass(frozen=True)
class Parsed:
    kind: Literal["open", "only_wake", "other"]
    name: str = ""


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w']+", " ", text.casefold().replace("’", "'")).split()


def has_wake_name(text: str) -> bool:
    return any(word in WAKE_NAMES for word in _words(text))


def _request(words: list[str]) -> str:
    return re.sub(r"^(please |can you |could you )+", "", " ".join(words))


def is_settings_request(name: str) -> bool:
    """Whether the app asked for is SARAH's own settings window."""
    words = name.split()
    return len(words) == 2 and words[0] in OWN_NAMES and words[1] in ("settings", "setting")


def clean_name(name: str) -> str:
    """An app name without the words people add around it."""
    return " ".join(re.sub(r"\b(please|the|for me)\b", " ", name).split())


def parse(text: str) -> Parsed:
    words = _words(text)
    heard_name = [i for i, word in enumerate(words) if word in WAKE_NAMES]
    if heard_name:
        # the last name that a command follows: "Sarah open Sarah Settings" has two
        start = next(
            (i for i in reversed(heard_name) if _request(words[i + 1 :]).partition(" ")[0] in VERBS),
            heard_name[-1],
        )
        words = words[start + 1 :]
    rest = _request(words)
    if rest in ("", "hey"):
        return Parsed("only_wake")
    verb, _, name = rest.partition(" ")
    name = clean_name(name)
    if verb in VERBS and name:
        return Parsed("open", name)
    return Parsed("other")
