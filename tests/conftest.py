import pytest

import sarah.__main__ as cli


@pytest.fixture(autouse=True)
def own_settings_are_never_read(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "USER_CONFIG_PATH", tmp_path / "user" / "config.toml", raising=False)
