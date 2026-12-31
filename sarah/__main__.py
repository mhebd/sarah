"""Command line entry point."""

import argparse
import sys
from pathlib import Path

from sarah import desktop, extension, facts, folders, media, radios, reminders, sound, status, websites
from sarah.apps import SETTINGS_APP, launch, list_apps, match_app
from sarah.assistant import Actions, Assistant
from sarah.audio import Microphone, MicrophoneError, SpeechDetector
from sarah.battery import BatteryWarning
from sarah.config import (
    FEATURE_MODELS,
    MODELS_DIR,
    USER_CONFIG_PATH,
    VOICEPRINT_PATH,
    ConfigError,
    load_config,
)
from sarah.enroll import run_training, wake_test
from sarah.feedback import Feedback
from sarah.listener import Listener
from sarah.notes import Notes
from sarah.reminders import Reminders
from sarah.service import LOCK_PATH, install, install_menu_entry, listening_lock, ready_marker
from sarah.speech import Speaker
from sarah.stt import HINT, Transcriber
from sarah.teach import TeachButton
from sarah.timers import Timers
from sarah.tray import Tray
from sarah.voices import VoiceDownloadError, download_voices, get_voice
from sarah.wake import PHRASES, Embedder, Voiceprint, VoiceprintError, WakeDetector
from sarah.windows import Placer

PROJECT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT / "config.toml"


def open_app(words: list[str]) -> int:
    config = load_config(CONFIG_PATH, USER_CONFIG_PATH)
    spoken = " ".join(words)
    app = match_app(spoken, list_apps(), config.aliases, config.match_cutoff)
    if app is None:
        print(f"{spoken}: not found")
        return 1
    if not launch(app):
        print(f"{app.name}: could not open")
        return 1
    print(f"Opening {app.name}")
    return 0


def setup() -> int:
    """Download the speech models and voices. The only step that uses the network."""
    import openwakeword
    from faster_whisper import WhisperModel
    from openwakeword.utils import download_models

    folder = Path(openwakeword.__file__).parent / "resources/models"
    # an installed package already has them, in a folder that cannot be written
    if not all((folder / name).exists() for name in FEATURE_MODELS):
        download_models(model_names=["hey_jarvis_v0.1"])  # also the embedding and VAD models
    WhisperModel("base.en", device="cpu", compute_type="int8", download_root=str(MODELS_DIR))
    download_voices(MODELS_DIR / "voices")
    print("Models and voices ready")
    return 0


def train() -> int:
    is_speech, embed = SpeechDetector(), Embedder()
    with Microphone() as mic:
        clear = run_training(mic, is_speech, embed, VOICEPRINT_PATH)
    print("If SARAH runs at login, load the new training: systemctl --user restart sarah")
    return 0 if clear else 1


def listen_for_wakes() -> int:
    config = load_config(CONFIG_PATH, USER_CONFIG_PATH)
    voiceprint = Voiceprint.load(VOICEPRINT_PATH)
    phrases = list(PHRASES) if config.allow_plain_sarah else [PHRASES[0]]
    offset = config.threshold_offset
    thresholds = {phrase: voiceprint.thresholds[phrase] + offset for phrase in phrases}
    detector = WakeDetector(voiceprint, Embedder(), phrases, offset)
    print(f"Wake phrases: {', '.join(phrases)}")
    with Microphone() as mic:
        wake_test(mic.frames(), SpeechDetector(), detector, thresholds)
    return 0


def report_problem(message: str) -> None:
    """Say it in a popup too: at login there is no terminal to read."""
    print(message, file=sys.stderr, flush=True)
    Feedback(False).notify(message)


def run(explain: bool) -> int:
    """Listen, once. Exit 1 asks systemd for a restart; 0 means restarting cannot help."""
    with listening_lock(LOCK_PATH) as free:
        if not free:
            report_problem("SARAH is already running. To stop the login service: systemctl --user stop sarah")
            return 0
        try:
            return listen(explain)
        except ConfigError as error:
            report_problem(f"SARAH cannot start. {error}")
        except VoiceprintError as error:
            report_problem(f"SARAH cannot start: {error}\nRun: python -m sarah train")
        except Exception as error:  # microphone or speech model
            report_problem(f"SARAH stopped: {error}")
            return 1
    return 0


def system_actions() -> Actions:
    """The real ones: they change this computer."""
    return Actions(
        volume=sound.change, media=media.control, brightness=desktop.brightness, dark_mode=desktop.dark_mode,
        quiet=desktop.do_not_disturb, wifi=radios.wifi, bluetooth=radios.bluetooth, screenshot=desktop.screenshot,
        lock=desktop.lock, time=facts.time_now,
        date=facts.date_today, battery=facts.battery, disk=status.disk_space, memory=status.memory_use,
        computer=status.computer_status, timers=Timers(), find_folder=folders.find,
        open_folder=folders.open_folder, open_website=websites.open_website,
        reminders=Reminders(reminders.default_path()), notes=Notes(), battery_warning=BatteryWarning(),
    )


def guess_names(config) -> tuple[list[str], list[str], list[str]]:
    """What a misheard command may name: the apps and their nicknames, the websites, and the folders that exist."""
    apps = [app.name for app in list_apps()] + list(config.aliases)  # read now, as find_app does
    found = [name for name in folders.names() if folders.find(name) is not None]
    return apps, list(config.websites), found


def listen(explain: bool) -> int:
    config = load_config(CONFIG_PATH, USER_CONFIG_PATH)
    voiceprint = Voiceprint.load(VOICEPRINT_PATH)
    phrases = list(PHRASES) if config.allow_plain_sarah else [PHRASES[0]]
    wake = WakeDetector(voiceprint, Embedder(), phrases, config.threshold_offset)
    transcriber = Transcriber(MODELS_DIR, HINT)
    speaker = Speaker(config.voice_name)
    if config.voice and not speaker.load():
        print("The chosen voice is not available; using the built-in one.", flush=True)

    def find_app(name, exact=False):  # the list is re-read, so newly installed apps are found
        return match_app(name, list_apps(), config.aliases, config.match_cutoff, exact)

    tray = Tray()
    tray.start()
    if config.hide_mic_icon:
        tray.wait_shown(2.0)  # so the desktop's icon does not flash up first
    listener = Listener(tray, config.hide_mic_icon)
    feedback = Feedback(
        config.voice, speak=speaker.say, popup_on_open=config.popup_on_open,
        language=get_voice(config.voice_name).language, teach_button=TeachButton(),
    )

    # imported at the first misheard command, not at start
    def guess_by_sound(heard: str):
        from sarah.sounds import guess

        return guess(heard, *guess_names(config))

    assistant = Assistant(
        wake, SpeechDetector(), transcriber.transcribe, find_app, launch, feedback,
        listener.flush, config,
        report=lambda event: print(event, flush=True), explain=explain,
        open_settings=lambda: launch(SETTINGS_APP), windows=Placer(), actions=system_actions(),
        transcribe_note=lambda audio: transcriber.transcribe(audio, hint=False),
        guess=guess_by_sound,
    )
    listening = f"Listening for: {', '.join(phrases)}. Press Ctrl+C to stop."
    try:
        with ready_marker():
            listener.run(assistant.feed, opened=lambda: print(listening, flush=True))
    finally:
        feedback.close()
        tray.close()
    print("Turned off from the tray.", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sarah")
    commands = parser.add_subparsers(dest="command")
    running = commands.add_parser("run", help="start listening (the default)")
    running.add_argument("--explain", action="store_true", help="show ignored speech in a popup")
    opening = commands.add_parser("open", help="open an app from typed text")
    opening.add_argument("words", nargs="+")
    commands.add_parser("setup", help="download the speech models, once")
    commands.add_parser("train", help="teach SARAH your voice")
    commands.add_parser("wake-test", help="show when SARAH wakes, for tuning")
    commands.add_parser("install-service", help="set SARAH to start at login")
    settings = commands.add_parser("settings", help="open the settings window")
    settings.add_argument("--teach", metavar="TEXT", help="open it to correct what was heard")
    commands.add_parser("tray", help="the tray icon; SARAH starts it herself")
    args = parser.parse_args(argv)
    try:
        if args.command in (None, "run"):
            return run(getattr(args, "explain", False))
        if args.command == "install-service":
            print(f"Wrote {install()}")
            print(f"Wrote {install_menu_entry()}")
            print(extension.install(PROJECT))
            print("Turn it on with: systemctl --user daemon-reload && systemctl --user enable --now sarah")
            return 0
        if args.command == "tray":
            from sarah.tray_icon import run_tray

            return run_tray()
        if args.command == "settings":
            from sarah.settings_window import run_window  # loads the window toolkit

            teach = [] if args.teach is None else [args.teach]
            return run_window(CONFIG_PATH, USER_CONFIG_PATH, VOICEPRINT_PATH, *teach)
        if args.command == "setup":
            return setup()
        if args.command == "train":
            return train()
        if args.command == "wake-test":
            return listen_for_wakes()
        return open_app(args.words)
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    except VoiceprintError as error:
        print(f"{error}\nRun: python -m sarah train", file=sys.stderr)
    except (MicrophoneError, VoiceDownloadError) as error:
        print(error, file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
