"""Settings: the project's config.toml holds the defaults, the user's file overrides it."""

import json
import os
import tempfile
import tomllib
import typing
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from pathlib import Path

MODELS_DIR = Path.home() / ".local/share/sarah/models"
# openWakeWord's support files, kept inside the library's own folder
FEATURE_MODELS = ("melspectrogram.onnx", "embedding_model.onnx", "silero_vad.onnx")
VOICEPRINT_PATH = Path.home() / ".config/sarah/voiceprint.npz"
USER_CONFIG_PATH = Path.home() / ".config/sarah/config.toml"


class ConfigError(Exception):
    """A settings file cannot be used."""


@dataclass(frozen=True)
class Config:
    voice: bool = True
    voice_name: str = "john"
    hide_mic_icon: bool = False
    popup_on_open: bool = True
    allow_plain_sarah: bool = False
    threshold_offset: float = 0.0
    command_timeout_s: float = 5.0
    silence_s: float = 0.8
    max_command_s: float = 8.0
    match_cutoff: float = 0.75
    aliases: dict[str, str] = field(default_factory=dict)
    corrections: dict[str, str] = field(default_factory=dict)  # misheard phrase: command meant
    tasks: dict[str, bool] = field(default_factory=dict)
    websites: dict[str, str] = field(default_factory=dict)  # what is said: address
    routines: dict[str, list[str]] = field(default_factory=dict)  # phrase: commands


def _read(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{path}: {error}") from error


def _is_a(value, expected) -> bool:
    if typing.get_origin(expected) is list:
        item = typing.get_args(expected)[0]
        return isinstance(value, list) and all(isinstance(v, item) for v in value)
    return isinstance(value, expected)


def _check(path: Path, data: dict) -> dict:
    types = {f.name: f.type for f in fields(Config)}
    for key, value in data.items():
        if key not in types:
            raise ConfigError(f"{path}: unknown setting '{key}'")
        expected = types[key]
        if expected in (bool, str):
            valid = isinstance(value, expected)
        elif expected is float:
            valid = isinstance(value, (int, float)) and not isinstance(value, bool)
            if valid:
                data[key] = float(value)
        else:
            item = typing.get_args(expected)[1]
            valid = isinstance(value, dict) and all(_is_a(v, item) for v in value.values())
        if not valid:
            raise ConfigError(f"{path}: '{key}' has the wrong type")
    return data


def load_config(path: Path, user_path: Path | None = None) -> Config:
    """The defaults in `path`, overridden key by key (tables whole) by `user_path`."""
    data = _check(path, _read(path))
    if user_path is not None:
        data |= _check(user_path, _read(user_path))
    return Config(**data)


@contextmanager
def atomic_write(path: Path) -> Iterator[typing.BinaryIO]:
    """Write a file readable by the user only, replacing `path` only if writing succeeds."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as file:
            yield file
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _quote(text: str) -> str:
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cs"))
    return json.dumps(text, ensure_ascii=False)


def _value(value) -> str:
    if isinstance(value, list):
        return f"[{', '.join(map(_value, value))}]"
    if isinstance(value, bool):
        return "true" if value else "false"
    return repr(value) if isinstance(value, float) else _quote(value)


def _toml(data: dict) -> str:
    lines = ["# Written by SARAH Settings."]
    lines += [f"{key} = {_value(v)}" for key, v in data.items() if not isinstance(v, dict)]
    for name, table in data.items():
        if isinstance(table, dict):
            lines += ["", f"[{name}]"]
            lines += [f"{_quote(key)} = {_value(v)}" for key, v in table.items()]
    return "\n".join(lines) + "\n"


def save_settings(user_path: Path, changes: dict) -> None:
    """Change some keys of the user's file. A damaged file is left alone."""
    data = _check(user_path, _check(user_path, _read(user_path)) | changes)
    with atomic_write(user_path) as file:
        file.write(_toml(data).encode())
