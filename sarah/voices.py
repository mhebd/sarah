"""The natural voices: which they are, and fetching them once."""

import hashlib
import os
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from sarah.config import MODELS_DIR

REVISION = "6992629d6fdfcf57cbf19cae34e747a532a390f6"  # pinned, so checksums stay true
BASE_URL = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}"
VOICES_DIR = MODELS_DIR / "voices"
DEFAULT_VOICE = "john"


@dataclass(frozen=True)
class VoiceFile:
    path: str  # in the piper-voices repository
    size: int
    digest: str  # SHA-256, or "git:" and the git blob SHA-1

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Voice:
    key: str
    label: str
    model: VoiceFile
    config: VoiceFile
    language: str = "en"  # SARAH replies in it
    speaker: int | None = None  # in a model that holds several


def _voice(key, label, locale, name, size, sha256, config_size, config_sha1) -> Voice:
    stem = f"en/{locale}/{name}/medium/{locale}-{name}-medium.onnx"
    return Voice(
        key, label,
        VoiceFile(stem, size, sha256),
        VoiceFile(f"{stem}.json", config_size, f"git:{config_sha1}"),
    )


_BANGLA_STEM = "bn/bn_BD/google/medium/bn_BD-google-medium.onnx"
_BANGLA_FILES = (
    VoiceFile(_BANGLA_STEM, 76782515, "825dd8c2315957e0287a14b9744eca1852a688bc369ae33cf8d005b28d9e4ab1"),
    VoiceFile(f"{_BANGLA_STEM}.json", 6556, "git:c3106c5a937ddeb9ddb244b1e5787617bddda4eb"),
)


VOICES = (
    _voice("joe", "Joe (male, US)", "en_US", "joe", 63221984,
           "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2",
           6284, "90f6ac5044e52f9353bb80d0dd61839b89d89d26"),
    _voice("john", "John (male, US)", "en_US", "john", 63531379,
           "789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988",
           4965, "dc2a9b58e311033bb24d6cee2d8ec5be2e8c3c9d"),
    _voice("norman", "Norman (male, US)", "en_US", "norman", 63531379,
           "b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71",
           4968, "64985a9c6620d5522c500dd42224be7998f83f39"),
    _voice("bryce", "Bryce (male, US)", "en_US", "bryce", 63531379,
           "dc9caa6c313199ffb5ac698b6e542fa6cba388aeaf2731e25262e33b9810aef1",
           4966, "2cbf22d4c9358974a8fba10bf6698194b8f0716b"),
    _voice("kristin", "Kristin (female, US)", "en_US", "kristin", 63531379,
           "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4",
           4968, "e94be84ab0dc3532b4b2b48cbb1f5d4a8746bedd"),
    _voice("linda", "Linda (female, US)", "en_US", "ljspeech", 63531379,
           "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22",
           4972, "73ecdec4f6ab17a437936652dfe3a925bb19e098"),
    _voice("cori", "Cori (female, UK)", "en_GB", "cori", 63221984,
           "2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995",
           6354, "a47e8f7e69350ede18e714dd08c4c96d769b81cf"),
    Voice("bangla1", "Bangla 1 (male)", *_BANGLA_FILES, "bn", 0),
    Voice("bangla2", "Bangla 2 (male)", *_BANGLA_FILES, "bn", 2),
    Voice("bangla3", "Bangla 3 (male)", *_BANGLA_FILES, "bn", 4),
    Voice("bangla4", "Bangla 4 (female)", *_BANGLA_FILES, "bn", 12),
)


def get_voice(key: str) -> Voice:
    """The voice called `key`, or the default for a name that is not one."""
    voices = {voice.key: voice for voice in VOICES}
    return voices.get(key, voices[DEFAULT_VOICE])


def is_installed(voice: Voice, folder: Path) -> bool:
    """Both files are there at their full size. Contents were checked on download."""
    try:
        return all((folder / f.name).stat().st_size == f.size for f in (voice.model, voice.config))
    except OSError:
        return False


def _matches(path: Path, file: VoiceFile) -> bool:
    size = path.stat().st_size
    if size != file.size:
        return False
    if file.digest.startswith("git:"):
        digest = hashlib.sha1(b"blob %d\0" % size + path.read_bytes()).hexdigest()
        return f"git:{digest}" == file.digest
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() == file.digest


class VoiceDownloadError(Exception):
    """A voice file could not be fetched, or is not what was expected."""


def _fetch(url: str, destination: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as response, destination.open("wb") as file:
        shutil.copyfileobj(response, file)


def download_voices(folder: Path, fetch=_fetch, say=print, voices=VOICES) -> None:
    """Fetch what is missing. A file is kept only if its checksum matches."""
    folder.mkdir(parents=True, exist_ok=True)
    for voice in voices:
        for file in (voice.model, voice.config):
            target, part = folder / file.name, folder / f"{file.name}.part"
            try:
                if target.is_file() and _matches(target, file):
                    continue
                say(f"Downloading {file.name}...")
                fetch(f"{BASE_URL}/{file.path}", part)
                if not _matches(part, file):
                    raise VoiceDownloadError(f"{file.name}: checksum does not match")
                os.replace(part, target)
            except OSError as error:
                raise VoiceDownloadError(f"{file.name}: {error}") from error
            finally:
                part.unlink(missing_ok=True)
