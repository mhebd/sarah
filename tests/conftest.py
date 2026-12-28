import pytest

import sarah.__main__ as cli


@pytest.fixture(autouse=True)
def own_settings_are_never_read(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "USER_CONFIG_PATH", tmp_path / "user" / "config.toml", raising=False)


@pytest.fixture(autouse=True)
def no_real_shell_settings(monkeypatch, tmp_path):
    """No test may change which GNOME extensions are switched on, or depend on an installed SARAH."""
    monkeypatch.setattr("sarah.extension.SYSTEM_DIR", tmp_path / "system-extensions")
    monkeypatch.setattr("sarah.extension._shell_settings", lambda: None)
