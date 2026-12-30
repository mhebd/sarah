from pathlib import Path

import pytest

from sarah import extension

FILES = Path(__file__).resolve().parent.parent / "extension"


class Settings:
    def __init__(self, enabled=(), disabled=()):
        self.values = {"enabled-extensions": list(enabled), "disabled-extensions": list(disabled)}

    def get_strv(self, key):
        return list(self.values[key])

    def set_strv(self, key, value):
        self.values[key] = value


def project(tmp_path):
    folder = tmp_path / "project" / "extension"
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text("{}")
    (folder / "extension.js").write_text("// code")
    return folder.parent


def test_copies_the_extension_and_switches_it_on(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    settings = Settings(enabled=["other@x"], disabled=[extension.UUID, "off@x"])
    said = extension.install(project(tmp_path), tmp_path / "system", settings)
    copied = tmp_path / "data/gnome-shell/extensions" / extension.UUID
    assert sorted(p.name for p in copied.iterdir()) == ["extension.js", "metadata.json"]
    assert settings.values == {"enabled-extensions": ["other@x", extension.UUID], "disabled-extensions": ["off@x"]}
    assert "Log out" in said


def test_leaves_a_packaged_extension_where_it_is(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    (tmp_path / "system" / extension.UUID).mkdir(parents=True)
    settings = Settings(enabled=[extension.UUID])
    extension.install(tmp_path / "no project files", tmp_path / "system", settings)
    assert not (tmp_path / "data").exists()
    assert settings.values["enabled-extensions"] == [extension.UUID]  # not added twice


def test_says_so_on_a_desktop_that_is_not_gnome(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert "cannot be moved" in extension.install(project(tmp_path), tmp_path / "system", None)


def test_shipped_extension_matches_the_code_that_calls_it():
    import json

    from sarah.windows import INTERFACE, PATH

    source = (FILES / "extension.js").read_text()
    assert json.loads((FILES / "metadata.json").read_text())["uuid"] == extension.UUID
    assert PATH in source and f'interface name="{INTERFACE}"' in source
    assert "get_title" not in source  # window titles are never read


def test_an_old_copy_of_your_own_does_not_hide_the_packaged_one(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    old = tmp_path / "data/gnome-shell/extensions" / extension.UUID
    old.mkdir(parents=True)
    (old / "extension.js").write_text("// old")
    other = old.parent / "someone@else"
    other.mkdir()
    (tmp_path / "system" / extension.UUID).mkdir(parents=True)
    extension.install(tmp_path, tmp_path / "system", Settings())
    assert not old.exists() and other.is_dir()


def test_a_source_folder_uses_its_own_extension_even_with_the_package_installed(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    (tmp_path / "system" / extension.UUID).mkdir(parents=True)
    extension.install(project(tmp_path), tmp_path / "system", Settings())
    assert (tmp_path / "data/gnome-shell/extensions" / extension.UUID / "extension.js").is_file()


def test_shipped_extension_declares_every_call_as_it_is_made():
    import json
    import re

    from sarah.windows import Shell

    calls = []

    def call(method, signature, args):
        calls.append((method, signature))
        reply = {"windows": [], "monitors": 1, "primary": 0, "only_primary": False, "active": 0, "workspaces": 1}
        return (json.dumps(reply),) if method == "List" else (True,)

    shell = Shell(call)
    shell.list(), shell.desk(), shell.move(1, 0, 0, False), shell.act(1, "switch")
    shell.place(1, (0, 0, 1, 1), True), shell.go(0)

    source = (FILES / "extension.js").read_text()
    declared = {
        name: "(" + "".join(re.findall(r'type="(\w)" direction="in"', body)) + ")"
        for name, body in re.findall(r'<method name="(\w+)">(.*?)</method>', source, re.DOTALL)
    }
    assert declared == dict(calls)
    for action in ("close", "minimize", "maximize", "restore", "shrink", "switch"):
        assert f"case '{action}':" in source
