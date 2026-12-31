import contextlib
import sys
import types

import pytest

import sarah.__main__ as cli
from sarah.apps import App
from sarah.audio import MicrophoneError
from sarah.config import FEATURE_MODELS

CLAUDE = App("com.anthropic.Claude.desktop", "Claude")


def test_open_launches_match(monkeypatch, capsys):
    launched = []
    monkeypatch.setattr(cli, "list_apps", lambda: [CLAUDE])
    monkeypatch.setattr(cli, "launch", lambda app: launched.append(app) or True)
    assert cli.main(["open", "claude", "desktop"]) == 0
    assert launched == [CLAUDE]
    assert "Claude" in capsys.readouterr().out


def test_open_unknown_app(monkeypatch, capsys):
    monkeypatch.setattr(cli, "list_apps", lambda: [CLAUDE])
    monkeypatch.setattr(cli, "launch", lambda app: (_ for _ in ()).throw(AssertionError))
    assert cli.main(["open", "photoshop"]) == 1
    assert "not found" in capsys.readouterr().out


def test_setup_downloads_models(monkeypatch, tmp_path):
    calls = []
    utils = types.ModuleType("openwakeword.utils")
    utils.download_models = lambda **kwargs: calls.append(("wake", kwargs))
    package = types.ModuleType("openwakeword")
    package.utils = utils
    package.__file__ = str(tmp_path / "openwakeword" / "__init__.py")
    whisper = types.ModuleType("faster_whisper")
    whisper.WhisperModel = lambda name, **kwargs: calls.append((name, kwargs))
    monkeypatch.setitem(sys.modules, "openwakeword", package)
    monkeypatch.setitem(sys.modules, "openwakeword.utils", utils)
    monkeypatch.setitem(sys.modules, "faster_whisper", whisper)
    monkeypatch.setattr(cli, "MODELS_DIR", tmp_path / "models")
    voices = []
    monkeypatch.setattr(cli, "download_voices", lambda folder: voices.append(folder))  # no network
    assert cli.main(["setup"]) == 0
    assert voices == [tmp_path / "models" / "voices"]
    assert calls[0] == ("wake", {"model_names": ["hey_jarvis_v0.1"]})
    assert calls[1] == (
        "base.en",
        {"device": "cpu", "compute_type": "int8", "download_root": str(tmp_path / "models")},
    )


def test_wake_test_without_training_says_to_train(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "VOICEPRINT_PATH", tmp_path / "none.npz")
    assert cli.main(["wake-test"]) == 1
    assert "python -m sarah train" in capsys.readouterr().err


def test_train_without_microphone_explains(monkeypatch, capsys):
    class Broken:
        def __enter__(self):
            raise MicrophoneError("cannot open the microphone: none")

        def __exit__(self, *exc):
            pass

    monkeypatch.setattr(cli, "Microphone", Broken)
    monkeypatch.setattr(cli, "SpeechDetector", lambda: None)
    monkeypatch.setattr(cli, "Embedder", lambda: None)
    assert cli.main(["train"]) == 1
    assert "cannot open the microphone" in capsys.readouterr().err


def test_no_subcommand_starts_listening(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "run", lambda explain: calls.append(explain) or 0)  # parsing only
    assert cli.main([]) == 0
    assert cli.main(["run", "--explain"]) == 0
    assert calls == [False, True]


@pytest.fixture
def popups(monkeypatch, tmp_path):
    """Run `sarah` with nothing real: no popup, lock in a temporary folder."""
    shown = []

    class Feedback:
        def __init__(self, voice):
            pass

        def notify(self, message):
            shown.append(message)

    monkeypatch.setattr(cli, "Feedback", Feedback)
    monkeypatch.setattr(cli, "LOCK_PATH", tmp_path / "sarah.lock")
    monkeypatch.setattr(cli, "CONFIG_PATH", tmp_path / "config.toml")
    monkeypatch.setattr(cli, "VOICEPRINT_PATH", tmp_path / "voiceprint.npz")
    return shown


@pytest.mark.parametrize("content", [None, b"junk"])
def test_run_without_a_usable_voiceprint_pops_up_and_does_not_restart(popups, content):
    if content is not None:
        cli.VOICEPRINT_PATH.write_bytes(content)
    assert cli.main([]) == 0  # exit 0, so systemd does not loop
    assert "python -m sarah train" in popups[0]


def test_run_with_a_bad_config_pops_up_and_does_not_restart(popups):
    cli.CONFIG_PATH.write_text("voise = true\n")
    assert cli.main([]) == 0
    assert "voise" in popups[0]


@pytest.mark.parametrize("error", [MicrophoneError("no microphone"), RuntimeError("model missing")])
def test_microphone_or_model_failure_pops_up_and_asks_for_a_restart(popups, monkeypatch, error):
    def fail(explain):
        raise error

    monkeypatch.setattr(cli, "listen", fail)
    assert cli.main([]) == 1
    assert str(error) in popups[0]


def test_only_one_sarah_listens(popups, monkeypatch):
    started = []

    def listen(explain):
        started.append(1)
        assert cli.main([]) == 0  # a second one, while the first is running
        return 0

    monkeypatch.setattr(cli, "listen", listen)
    assert cli.main([]) == 0
    assert started == [1]
    assert "already running" in popups[0]
    monkeypatch.setattr(cli, "listen", lambda explain: started.append(2) or 0)
    assert cli.main([]) == 0  # free again afterwards
    assert started == [1, 2]


def test_setup_says_when_a_voice_cannot_be_downloaded(monkeypatch, capsys):
    def fail():
        raise cli.VoiceDownloadError("john: checksum does not match")

    monkeypatch.setattr(cli, "setup", fail)
    assert cli.main(["setup"]) == 1
    assert "checksum" in capsys.readouterr().err


def test_settings_opens_the_window_with_the_three_files(monkeypatch):
    opened = []
    window = types.ModuleType("sarah.settings_window")
    window.run_window = lambda *paths: opened.append(paths) or 0
    monkeypatch.setitem(sys.modules, "sarah.settings_window", window)
    assert cli.main(["settings"]) == 0
    assert opened == [(cli.CONFIG_PATH, cli.USER_CONFIG_PATH, cli.VOICEPRINT_PATH)]


def test_tray_subcommand_runs_the_icon(monkeypatch):
    module = types.ModuleType("sarah.tray_icon")
    module.run_tray = lambda: 0
    monkeypatch.setitem(sys.modules, "sarah.tray_icon", module)
    assert cli.main(["tray"]) == 0


def test_setup_leaves_the_wake_support_files_it_already_has(monkeypatch, tmp_path):
    """An installed package ships them in a folder the user cannot write to."""
    models = tmp_path / "openwakeword" / "resources" / "models"
    models.mkdir(parents=True)
    for name in FEATURE_MODELS:
        (models / name).write_bytes(b"model")
    utils = types.ModuleType("openwakeword.utils")
    utils.download_models = lambda **kwargs: (_ for _ in ()).throw(AssertionError("would write"))
    package = types.ModuleType("openwakeword")
    package.utils = utils
    package.__file__ = str(tmp_path / "openwakeword" / "__init__.py")
    whisper = types.ModuleType("faster_whisper")
    whisper.WhisperModel = lambda name, **kwargs: None
    monkeypatch.setitem(sys.modules, "openwakeword", package)
    monkeypatch.setitem(sys.modules, "openwakeword.utils", utils)
    monkeypatch.setitem(sys.modules, "faster_whisper", whisper)
    monkeypatch.setattr(cli, "MODELS_DIR", tmp_path / "models")
    monkeypatch.setattr(cli, "download_voices", lambda folder: None)
    assert cli.main(["setup"]) == 0


def test_the_real_actions_are_wired_to_their_modules():
    actions = cli.system_actions()
    assert (actions.volume, actions.media, actions.brightness) == (cli.sound.change, cli.media.control, cli.desktop.brightness)
    assert (actions.dark_mode, actions.quiet) == (cli.desktop.dark_mode, cli.desktop.do_not_disturb)
    assert (actions.wifi, actions.bluetooth) == (cli.radios.wifi, cli.radios.bluetooth)
    assert (actions.screenshot, actions.lock) == (cli.desktop.screenshot, cli.desktop.lock)
    assert (actions.time, actions.date, actions.battery) == (cli.facts.time_now, cli.facts.date_today, cli.facts.battery)
    assert (actions.find_folder, actions.open_folder) == (cli.folders.find, cli.folders.open_folder)
    status = cli.status
    assert (actions.disk, actions.memory, actions.computer) == (status.disk_space, status.memory_use, status.computer_status)
    assert isinstance(actions.battery_warning, cli.BatteryWarning)
    assert actions.open_website == cli.websites.open_website
    assert actions.reminders.path == cli.reminders.default_path()
    assert isinstance(actions.notes, cli.Notes)


def test_settings_takes_the_text_to_teach(monkeypatch):
    opened = []
    window = types.ModuleType("sarah.settings_window")
    window.run_window = lambda *arguments: opened.append(arguments[3:]) or 0
    monkeypatch.setitem(sys.modules, "sarah.settings_window", window)
    assert cli.main(["settings", "--teach=mix song"]) == 0
    assert cli.main(["settings", "--teach=--help me"]) == 0
    assert cli.main(["settings"]) == 0
    assert opened == [("mix song",), ("--help me",), ()]


@pytest.mark.parametrize("fails", [False, True])
def test_listening_gives_heard_popups_a_button_and_ends_it_with_sarah(monkeypatch, tmp_path, fails):
    seen = []

    class Anything:
        off = False

        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    class Button(Anything):
        def close(self):
            seen.append("closed")

    class Listener(Anything):
        def run(self, feed, opened):
            if fails:
                raise MicrophoneError("gone")

    monkeypatch.setattr(cli, "CONFIG_PATH", tmp_path / "none.toml")
    monkeypatch.setattr(cli.Voiceprint, "load", lambda path: None)
    for name in ("Embedder", "WakeDetector", "Transcriber", "Speaker", "Tray", "SpeechDetector"):
        monkeypatch.setattr(cli, name, Anything)
    monkeypatch.setattr(cli, "Listener", Listener)
    monkeypatch.setattr(cli, "TeachButton", Button)
    monkeypatch.setattr(cli, "system_actions", lambda: None)
    monkeypatch.setattr(cli, "ready_marker", contextlib.nullcontext)
    monkeypatch.setattr(cli, "Feedback", lambda *args, **kwargs: seen.append(type(kwargs["teach_button"]).__name__) or kwargs["teach_button"])
    if fails:
        with pytest.raises(MicrophoneError):
            cli.listen(False)
    else:
        assert cli.listen(False) == 0
    assert seen == ["Button", "closed"]


def test_a_guess_is_given_the_apps_nicknames_websites_and_folders_that_exist(monkeypatch):
    from sarah.config import Config
    from sarah.folders import Folder

    monkeypatch.setattr(cli, "list_apps", lambda: [App("t.desktop", "Terminal"), App("f.desktop", "Files")])
    monkeypatch.setattr(cli.folders, "find", lambda name: Folder(name, "/x") if name in ("Music", "Downloads") else None)
    config = Config(aliases={"term": "t.desktop"}, websites={"YouTube": "https://www.youtube.com"})
    assert cli.guess_names(config) == (["Terminal", "Files", "term"], ["YouTube"], ["Downloads", "Music"])
