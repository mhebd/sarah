import shutil
import subprocess
from importlib import metadata
from pathlib import Path

import pytest

from deb import build_deb
from sarah.config import FEATURE_MODELS


class Dist:
    """A stand-in installed library."""

    def __init__(self, site, files=(), requires=()):
        self.site, self.files, self.requires = Path(site), [Path(f) for f in files], list(requires)

    def locate_file(self, path):
        return self.site / path


def finder(**dists):
    def find(name):
        try:
            return dists[name.replace("-", "_")]
        except KeyError:
            raise metadata.PackageNotFoundError(name)

    return find


def write(path, text="x", mode=0o664):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)
    return path


def test_collects_what_is_needed_and_names_system_libraries(tmp_path):
    find = finder(
        app=Dist(tmp_path, requires=["helper>=1", "certifi", "tflite-runtime", "extra ; extra == 'gpu'", "web[fast]"]),
        helper=Dist(tmp_path),
        web=Dist(tmp_path, requires=["speed ; extra == 'fast'", "windows-only ; sys_platform == 'win32'"]),
        speed=Dist(tmp_path),
        certifi=Dist("/usr/lib/python3/dist-packages"),
    )
    bundled, system = build_deb.closure(["app"], tmp_path, find)
    assert len(bundled) == 4  # app, helper, web, speed
    assert system == ["python3-certifi"]


@pytest.mark.parametrize("dists", [{}, {"other": Dist("/usr/lib/python3/dist-packages")}])
def test_a_library_the_package_could_not_provide_stops_the_build(tmp_path, dists):
    find = finder(app=Dist(tmp_path, requires=["other"]), **dists)
    with pytest.raises(build_deb.BuildError, match="other"):
        build_deb.closure(["app"], tmp_path, find)


def make_project(tmp_path):
    project = tmp_path / "My App & Hub"
    write(project / "sarah" / "__init__.py", '__version__ = "1.2.3"\n')
    write(project / "sarah" / "__pycache__" / "old.pyc")
    write(project / "config.toml")
    write(project / "README.md")
    write(project / "SECURITY.md")
    write(project / "LICENSE")
    write(project / "extension" / "extension.js")
    write(project / "extension" / "metadata.json")
    write(project / ".venv" / "secret.npz")
    site = tmp_path / "site-packages"
    write(site / "lib" / "code.py")
    write(site / "lib" / "native.so", mode=0o775)
    write(site / "lib" / "__pycache__" / "code.pyc")
    write(tmp_path / "bin" / "script")
    for name in FEATURE_MODELS + ("hey_jarvis_v0.1.onnx",):
        write(site / "openwakeword" / "resources" / "models" / name)
    dist = Dist(site, files=["lib/code.py", "lib/native.so", "lib/__pycache__/code.pyc", "../bin/script"])
    return project, site, dist


def staged(tmp_path):
    project, site, dist = make_project(tmp_path)
    root = tmp_path / "root"
    build_deb.stage(root, project, site, [dist], ["python3-certifi"], "1.2.3")
    return root


def files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() or p.is_symlink())


def test_package_layout_holds_only_what_it_should(tmp_path):
    site = "opt/sarah/.venv/lib/python3.12/site-packages"
    assert files(staged(tmp_path)) == sorted([
        "DEBIAN/control",
        "opt/sarah/LICENSE",
        "opt/sarah/README.md",
        "opt/sarah/SECURITY.md",
        "opt/sarah/config.toml",
        "opt/sarah/sarah/__init__.py",
        "opt/sarah/.venv/pyvenv.cfg",
        "opt/sarah/.venv/bin/python",
        "opt/sarah/.venv/bin/python3",
        "opt/sarah/.venv/bin/python3.12",
        f"{site}/lib/code.py",
        f"{site}/lib/native.so",
        *(f"{site}/openwakeword/resources/models/{name}" for name in FEATURE_MODELS),
        "usr/bin/sarah",
        "usr/share/applications/org.sarah.Settings.desktop",
        "usr/share/gnome-shell/extensions/sarah-windows@mhebd.github.io/extension.js",
        "usr/share/gnome-shell/extensions/sarah-windows@mhebd.github.io/metadata.json",
    ])


def test_command_menu_entry_and_permissions(tmp_path):
    root = staged(tmp_path)
    command = root / "usr/bin/sarah"
    assert command.read_text() == '#!/bin/sh\ncd /opt/sarah && exec /opt/sarah/.venv/bin/python -m sarah "$@"\n'
    assert command.stat().st_mode & 0o777 == 0o755
    entry = (root / "usr/share/applications/org.sarah.Settings.desktop").read_text()
    assert 'Exec="/opt/sarah/.venv/bin/python" -m sarah settings\nPath=/opt/sarah\n' in entry
    site = root / "opt/sarah/.venv/lib/python3.12/site-packages/lib"
    assert (site / "code.py").stat().st_mode & 0o777 == 0o644
    assert (site / "native.so").stat().st_mode & 0o777 == 0o755
    assert (root / "opt/sarah/.venv/bin/python3.12").readlink() == Path("/usr/bin/python3.12")


def test_control_file_requires_the_system_parts(tmp_path):
    control = (staged(tmp_path) / "DEBIAN/control").read_text()
    fields = dict(line.split(": ", 1) for line in control.splitlines() if not line.startswith(" "))
    assert fields["Package"] == "sarah" and fields["Version"] == "1.2.3"
    assert fields["Architecture"] == "amd64"
    depends = fields["Depends"].split(", ")
    for name in ("python3.12", "python3 (<< 3.13)", "python3-gi", "libportaudio2", "python3-certifi",
                 "gir1.2-ayatanaappindicator3-0.1", "libnotify-bin", "speech-dispatcher", "libglib2.0-bin"):
        assert name in depends
    assert int(fields["Installed-Size"]) >= 0
    assert "@" not in fields["Maintainer"].replace("noreply@localhost", "")  # no one's address


def test_package_has_no_scripts_that_run_as_root(tmp_path):
    assert sorted(p.name for p in (staged(tmp_path) / "DEBIAN").iterdir()) == ["control"]


@pytest.mark.skipif(not shutil.which("dpkg-deb"), reason="dpkg-deb is not installed")
def test_packs_into_a_deb_owned_by_root(tmp_path):
    deb = build_deb.pack(staged(tmp_path), tmp_path / "dist" / "sarah.deb")
    listing = subprocess.run(["dpkg-deb", "--contents", str(deb)], capture_output=True, text=True, check=True).stdout
    assert "./usr/bin/sarah" in listing
    assert {line.split()[1] for line in listing.splitlines()} == {"root/root"}
