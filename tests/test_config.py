from pathlib import Path

import pytest

from sarah.config import Config, ConfigError, load_config, save_settings


def write(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text)
    return path


def test_missing_file_gives_defaults(tmp_path):
    assert load_config(tmp_path / "none.toml") == Config()


def test_reads_values_and_aliases(tmp_path):
    path = write(tmp_path, 'voice = false\nsilence_s = 1\n[aliases]\n"vs code" = "code.desktop"\n')
    config = load_config(path)
    assert config.voice is False
    assert config.silence_s == 1.0
    assert config.aliases == {"vs code": "code.desktop"}


def test_unknown_key_is_named(tmp_path):
    with pytest.raises(ConfigError, match="voise"):
        load_config(write(tmp_path, "voise = false\n"))


@pytest.mark.parametrize(
    "text", ['voice = "no"\n', "silence_s = true\n", 'aliases = "x"\n', "[aliases]\nweb = 3\n"]
)
def test_wrong_type(tmp_path, text):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, text))


def test_broken_toml(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, "voice = = false\n"))


def test_user_file_overrides_defaults_key_by_key(tmp_path):
    defaults = write(tmp_path, 'voice = true\nsilence_s = 1.0\n[aliases]\na = "a.desktop"\nb = "b.desktop"\n')
    user = tmp_path / "user.toml"
    user.write_text('voice = false\n[aliases]\nc = "c.desktop"\n')
    config = load_config(defaults, user)
    assert (config.voice, config.silence_s, config.aliases) == (False, 1.0, {"c": "c.desktop"})


def test_new_settings_have_defaults(tmp_path):
    config = load_config(tmp_path / "none.toml", tmp_path / "none-either.toml")
    assert (config.voice_name, config.tasks) == ("john", {})


def test_error_names_the_damaged_user_file(tmp_path):
    user = tmp_path / "mine.toml"
    user.write_text("voice = = 1\n")
    with pytest.raises(ConfigError, match="mine.toml"):
        load_config(write(tmp_path, ""), user)


@pytest.mark.parametrize("text", ['[tasks]\nopen_apps = "no"\n', "voice_name = 3\n"])
def test_new_settings_are_type_checked(tmp_path, text):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, text))


def test_save_keeps_other_keys_and_round_trips_awkward_text(tmp_path):
    path = tmp_path / "sub" / "config.toml"
    aliases = {'my "best" \\ app': "a.desktop", "Κλοντ\u200c": "b.desktop", "a.b = c": "c.desktop"}
    save_settings(path, {"voice": False, "threshold_offset": -0.01})
    save_settings(path, {"aliases": aliases, "tasks": {"open_apps": False}, "voice_name": "joe"})
    config = load_config(tmp_path / "none.toml", path)
    assert (config.voice, config.threshold_offset, config.voice_name) == (False, -0.01, "joe")
    assert (config.aliases, config.tasks) == (aliases, {"open_apps": False})


def test_save_drops_control_characters(tmp_path):
    path = tmp_path / "config.toml"
    save_settings(path, {"aliases": {"a\x7fb\n": "a.desktop"}})
    assert load_config(tmp_path / "none.toml", path).aliases == {"ab": "a.desktop"}


def test_save_refuses_to_overwrite_a_damaged_file(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("voice = = 1\n")
    with pytest.raises(ConfigError):
        save_settings(path, {"voice": False})
    assert path.read_text() == "voice = = 1\n"


def test_save_refuses_a_bad_value(tmp_path):
    path = tmp_path / "config.toml"
    with pytest.raises(ConfigError):
        save_settings(path, {"voice": "no"})
    assert not path.exists()


def test_mic_icon_is_not_hidden_unless_asked(tmp_path):
    assert load_config(tmp_path / "none.toml").hide_mic_icon is False


def test_opening_popup_is_on_unless_switched_off(tmp_path):
    assert load_config(tmp_path / "none.toml").popup_on_open is True


def test_corrections_are_kept_as_nicknames_are(tmp_path):
    assert load_config(write(tmp_path, "voice = false\n")).corrections == {}  # an older file
    path = tmp_path / "sub" / "config.toml"
    corrections = {"mix song": "next song", 'say "a" \\ b': "open a & <b>"}
    save_settings(path, {"corrections": corrections})
    assert load_config(tmp_path / "none.toml", path).corrections == corrections
    save_settings(path, {"corrections": {}})
    defaults = write(tmp_path, '[corrections]\n"a b" = "pause"\n')
    assert load_config(defaults).corrections == {"a b": "pause"}
    assert load_config(defaults, path).corrections == {}  # the user's table replaces the whole


@pytest.mark.parametrize("text", ["corrections = 3\n", "[corrections]\nmix = 1\n"])
def test_corrections_are_type_checked(tmp_path, text):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, text))


def test_websites_and_routines_are_kept_as_the_other_tables_are(tmp_path):
    older = load_config(write(tmp_path, "voice = false\n"))
    assert (older.websites, older.routines) == ({}, {})
    path = tmp_path / "sub" / "config.toml"
    websites = {'My "site" \\ [1]': 'https://example.com/a?q="b"&c=\\[d]', "বাংলা": "https://example.com/বাংলা"}
    routines = {'say "a" \\ [b]': ['open "x" \\ y', "[volume 30]", "বাংলা লেখা", "a, b # c = d"], "empty": []}
    save_settings(path, {"websites": websites, "routines": routines})
    config = load_config(tmp_path / "none.toml", path)
    assert (config.websites, config.routines) == (websites, routines)
    save_settings(path, {"voice": False})  # writing something else keeps them
    config = load_config(tmp_path / "none.toml", path)
    assert (config.websites, config.routines) == (websites, routines)


def test_the_users_websites_and_routines_replace_the_whole_table(tmp_path):
    defaults = write(tmp_path, '[websites]\na = "https://a.example"\n[routines]\n"r one" = ["mute"]\n')
    user = tmp_path / "user.toml"
    user.write_text("voice = false\n")
    config = load_config(defaults, user)
    assert (config.websites, config.routines) == ({"a": "https://a.example"}, {"r one": ["mute"]})
    save_settings(user, {"websites": {}, "routines": {}})
    config = load_config(defaults, user)
    assert (config.websites, config.routines) == ({}, {})


@pytest.mark.parametrize(
    "text",
    [
        "websites = 3\n", "[websites]\na = 1\n", '[websites]\na = ["b"]\n',
        "routines = 3\n", '[routines]\na = "mute"\n', "[routines]\na = [1]\n", '[routines]\na = [["mute"]]\n',
    ],
)
def test_websites_and_routines_are_type_checked(tmp_path, text):
    with pytest.raises(ConfigError, match="has the wrong type"):
        load_config(write(tmp_path, text))


def test_the_project_starts_with_a_few_websites_and_no_routine(tmp_path):
    config = load_config(Path(__file__).resolve().parents[1] / "config.toml")
    assert list(config.websites) == ["YouTube", "Google", "Gmail", "Facebook", "GitHub", "WhatsApp"]
    assert all(address.startswith("https://") for address in config.websites.values())
    assert config.routines == {}
