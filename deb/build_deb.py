"""Build dist/sarah_<version>_amd64.deb from this folder and its virtualenv. Needs no network.

    .venv/bin/python deb/build_deb.py

The package carries SARAH and her Python libraries in /opt/sarah. Speech models and
voices are downloaded by each user with `sarah setup`; voice data is never packaged.
"""

import compileall
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))  # also when run as a script

from packaging.requirements import Requirement  # noqa: E402

from sarah import __version__  # noqa: E402
from sarah.config import FEATURE_MODELS  # noqa: E402
from sarah.extension import SYSTEM_DIR, UUID  # noqa: E402
from sarah.service import render_menu_entry  # noqa: E402

HOME = Path("/opt/sarah")
PYTHON = "python3.12"  # the bundled libraries are compiled for this one
SKIPPED = {"tflite-runtime"}  # left out on purpose: SARAH runs the ONNX models
FROM_SYSTEM = {  # libraries the virtualenv takes from the system, and their apt packages
    "certifi": "python3-certifi",
    "filelock": "python3-filelock",
    "packaging": "python3-packaging",
    "pyyaml": "python3-yaml",
    "urllib3": "python3-urllib3",
}
APT_DEPENDS = [
    PYTHON, "python3 (<< 3.13)", "python3-gi", "libportaudio2", "espeak-ng",
    "speech-dispatcher", "libnotify-bin", "libgtk-3-bin", "libglib2.0-bin", "gir1.2-gtk-4.0",
    "gir1.2-adw-1 (>= 1.5)", "gir1.2-gtk-3.0", "gir1.2-ayatanaappindicator3-0.1",
]
CONTROL = """\
Package: sarah
Version: {version}
Architecture: amd64
Maintainer: SARAH project <noreply@localhost>
Installed-Size: {size}
Depends: {depends}
Section: utils
Priority: optional
Description: Offline voice assistant that opens desktop apps
 Say "Hey Sarah, open <app>". Each user runs "sarah setup" once to download the
 speech models and voices, then "sarah train" to teach SARAH their voice.
"""


class BuildError(Exception):
    """The package would not work on another computer."""


def requirement_names(project: Path) -> list[str]:
    lines = []
    for name in ("requirements.txt", "requirements-nodeps.txt"):
        lines += (project / name).read_text().splitlines()
    return [n for line in lines if "==" in line and (n := line.split("==")[0].strip()) != "pytest"]


def closure(names, site_packages: Path, find=metadata.distribution) -> tuple[list, list[str]]:
    """The libraries to bundle, and the apt packages for those that come from the system."""
    bundled, system, seen = {}, set(), set()
    todo = [(name, frozenset()) for name in names]
    while todo:
        name, extras = todo.pop()
        key = name.lower().replace("_", "-").replace(".", "-")
        if (key, extras) in seen or key in SKIPPED:
            continue
        seen.add((key, extras))
        try:
            found = find(name)
        except metadata.PackageNotFoundError as error:
            raise BuildError(f"{name} is not installed") from error
        if Path(found.locate_file("")).resolve() == site_packages.resolve():
            bundled[key] = found
        elif key in FROM_SYSTEM:
            system.add(FROM_SYSTEM[key])
        else:
            raise BuildError(f"{name} comes from the system and has no apt package listed")
        for text in found.requires or []:
            need = Requirement(text)
            if need.marker is None or any(need.marker.evaluate({"extra": e}) for e in extras or {""}):
                todo.append((need.name, frozenset(need.extras)))
    return [bundled[key] for key in sorted(bundled)], sorted(system)


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(0o755 if source.stat().st_mode & 0o111 else 0o644)


def _write(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def stage(root: Path, project: Path, site_packages: Path, bundled, system, version: str) -> None:
    """Lay out under `root` every file the package installs."""
    home = root / HOME.relative_to("/")
    venv = home / ".venv"
    site = venv / "lib" / PYTHON / "site-packages"

    for source in sorted((project / "sarah").rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts:
            _copy(source, home / source.relative_to(project))
    for name in ("config.toml", "README.md", "SECURITY.md", "LICENSE"):
        _copy(project / name, home / name)

    for library in bundled:
        for file in library.files or []:
            source = Path(library.locate_file(file))
            # "../" entries are console scripts outside site-packages
            if ".." not in file.parts and "__pycache__" not in file.parts and source.is_file():
                _copy(source, site / file)
    models = Path("openwakeword/resources/models")  # downloaded later, so not in any file list
    for name in FEATURE_MODELS:
        _copy(site_packages / models / name, site / models / name)

    _write(venv / "pyvenv.cfg", "home = /usr/bin\ninclude-system-site-packages = true\n")
    (venv / "bin").mkdir(parents=True, exist_ok=True)
    (venv / "bin" / PYTHON).symlink_to(f"/usr/bin/{PYTHON}")
    for name in ("python", "python3"):
        (venv / "bin" / name).symlink_to(PYTHON)

    command = f'#!/bin/sh\ncd {HOME} && exec {HOME}/.venv/bin/python -m sarah "$@"\n'
    _write(root / "usr/bin/sarah", command, 0o755)
    entry = render_menu_entry(HOME, HOME / ".venv/bin/python")
    _write(root / "usr/share/applications/org.sarah.Settings.desktop", entry)
    for name in ("extension.js", "metadata.json"):
        _copy(project / "extension" / name, root / SYSTEM_DIR.relative_to("/") / UUID / name)

    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    control = CONTROL.format(version=version, size=size // 1024, depends=", ".join(APT_DEPENDS + system))
    _write(root / "DEBIAN/control", control)


def pack(root: Path, out: Path) -> Path:
    for folder in [root, *(p for p in root.rglob("*") if p.is_dir() and not p.is_symlink())]:
        folder.chmod(0o755)
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(root), str(out)], check=True)
    return out


def main() -> int:
    site_packages = PROJECT / ".venv/lib" / PYTHON / "site-packages"
    if Path(sys.prefix).resolve() != (PROJECT / ".venv").resolve():
        raise BuildError("Run with the project's virtualenv: .venv/bin/python deb/build_deb.py")
    bundled, system = closure(requirement_names(PROJECT), site_packages)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "root"
        stage(root, PROJECT, site_packages, bundled, system, __version__)
        # compiled now: the installed folder is read-only to the person running SARAH
        compileall.compile_dir(root / "opt", quiet=2, stripdir=str(root), prependdir="/")
        out = pack(root, PROJECT / "dist" / f"sarah_{__version__}_amd64.deb")
    print(f"Built {out} ({out.stat().st_size / 1e6:.0f} MB, {len(bundled)} bundled libraries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
