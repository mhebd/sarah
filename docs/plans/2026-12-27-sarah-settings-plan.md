# SARAH Settings window and natural voices: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A "SARAH Settings" window that controls the background assistant, and seven natural offline voices.

**Architecture:** The window writes `~/.config/sarah/config.toml` and drives `sarah.service` through `systemctl --user`. All logic lives in GTK-free modules that pytest can test; `settings_window.py` only draws and forwards. Piper makes the speech, from voice files downloaded once.

**Tech Stack:** Python 3.12, GTK 4.14 + libadwaita 1.5, `piper-tts` 1.9.2 (import name `piper_tts`), `sounddevice`, systemd user service, pytest.

**Spec:** [docs/specs/2026-12-27-sarah-settings-design.md](../specs/2026-12-27-sarah-settings-design.md)

## Global Constraints

- No network use by the window or the service. Downloads happen only in `python -m sarah setup`.
- No voice audio is saved, during retraining or testing. Transcripts and voiceprint values are never logged.
- Launch only desktop-menu apps, with an argument list. Never `shell=True`.
- A cancelled or failed retrain keeps the old voice training.
- Tests never use a microphone, play sound, run a real `systemctl`, launch an app, touch the network or read the user's own settings.
- Stop the login service before building (`systemctl --user stop sarah`), because it runs from this working tree. Start it again at the end.
- Branch `sarah-settings`. Nothing is pushed. Commits end with the session's `Co-Authored-By` line.
- Each task updates `CHANGELOG.md`, and the documents named in it, in its own commit.
- Run tests with `.venv/bin/python -m pytest -q`.

## Review Focus

1. Many settings changes within five minutes: systemd's start limit (5 in 300 s) must not leave SARAH dead (Task 3).
2. The window is closed, or training fails, mid-retrain: SARAH is listening again, with the old training (Task 4).
3. A nickname containing quotes, a backslash or non-Latin text: the settings file still loads (Task 1).
4. A voice file is missing or half-downloaded: SARAH still speaks, and `setup` fetches it again (Task 5).
5. Dragging the sensitivity slider: one restart, not dozens (Task 6).

---

### Task 1: User settings file

**Files:** Modify `sarah/config.py`, `sarah/__main__.py`, `sarah/wake.py`; create `tests/conftest.py`; test `tests/test_config.py`, `tests/test_wake.py`.

**Interfaces:**
- Produces: `USER_CONFIG_PATH = Path.home() / ".config/sarah/config.toml"`; new `Config` fields `voice_name: str = "john"`, `tasks: dict[str, bool]`; `load_config(path: Path, user_path: Path | None = None) -> Config`; `save_settings(user_path: Path, changes: dict) -> None`.

- [ ] **Step 1: Failing tests**

```python
def test_user_file_overrides_defaults_key_by_key(tmp_path):
    # defaults: voice = true, silence_s = 1.0, [aliases] a, b ; user: voice = false, [aliases] c
    assert (config.voice, config.silence_s, config.aliases) == (False, 1.0, {"c": "c.desktop"})

def test_error_names_the_damaged_user_file(tmp_path):      # ConfigError message contains its path
def test_tasks_must_be_true_or_false(tmp_path):            # '[tasks]\nopen_apps = "no"' -> ConfigError

def test_save_keeps_other_keys_and_round_trips_awkward_text(tmp_path):
    aliases = {'my "best" \\ app': "a.desktop", "Κλοντ": "b.desktop"}
    save_settings(path, {"voice": False}); save_settings(path, {"aliases": aliases, "tasks": {"open_apps": False}})
    config = load_config(tmp_path / "none.toml", path)
    assert (config.voice, config.aliases, config.tasks) == (False, aliases, {"open_apps": False})

def test_save_refuses_to_overwrite_a_damaged_file(tmp_path):   # ConfigError, file unchanged
def test_voiceprint_save_replaces_atomically(tmp_path, monkeypatch):
    # np.savez raising during a second save leaves the first voiceprint loadable; mode stays 0600
```

- [ ] **Step 2:** Run; expected FAIL (no `save_settings`, no user path).
- [ ] **Step 3: Implement.** The user file's tables replace the default tables. `save_settings` writes TOML itself (strings via `json.dumps(..., ensure_ascii=False)`, control characters removed) to a temporary file, then `os.replace`. `Voiceprint.save` does the same, keeping mode 0600. `__main__` passes `USER_CONFIG_PATH` to every `load_config`. `tests/conftest.py`: an autouse fixture pointing `sarah.__main__.USER_CONFIG_PATH` into `tmp_path`.
- [ ] **Step 4:** Run; expected all pass.
- [ ] **Step 5: Commit** `feat: user settings file` (also `docs/ARCHITECTURE.md`).

### Task 2: Task switch and "open SARAH Settings"

**Files:** Create `sarah/tasks.py`; modify `sarah/intent.py`, `sarah/assistant.py`, `sarah/__main__.py`; test `tests/test_intent.py`, `tests/test_assistant.py`, `tests/test_apps.py`.

**Interfaces:**
- Consumes: `Config.tasks`.
- Produces: `Task(key: str, label: str, off_reply: str)`, `OPEN_APPS`, `TASKS`, `is_on(config, task) -> bool` (missing means on); `is_settings_request(name: str) -> bool`; `Assistant(..., open_settings: Callable[[], bool] = lambda: False)`; `SETTINGS_APP = App("org.sarah.Settings.desktop", "SARAH Settings")` in `sarah/apps.py`.

- [ ] **Step 1: Failing tests**

```python
@pytest.mark.parametrize("text,name", [
    ("Sarah, open SARAH Settings", "sarah settings"),
    ("Hey Sarah, please open Sarah's settings.", "sarah's settings"),
    ("Sara. Hey Sarah open Claude", "claude"),
])
def test_parse_starts_at_the_last_name_followed_by_a_command(text, name): ...
# "Hey Sarah" and "open claude Sarah" stay "only_wake"
# is_settings_request: True for "sarah settings", "sara's setting"; False for "settings", "sarah"

def test_task_off_says_so_and_opens_nothing():      # said == ["Opening apps is turned off"], launched == []
def test_settings_opens_even_with_open_apps_off():  # open_settings called once, said == ["Opening SARAH Settings"]
def test_plain_settings_is_still_the_system_app():
    assert match_app("settings", [App("s.desktop", "Settings"), SETTINGS_APP], {}, 0.75).id == "s.desktop"
```

- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement.** Settings request is checked before the task switch. A false return from `open_settings` says "I couldn't open SARAH Settings". `__main__.listen` passes `open_settings=lambda: launch(SETTINGS_APP)`.
- [ ] **Step 4:** Run; expected all pass.
- [ ] **Step 5: Commit** `feat: task switch and voice command for settings` (also `README.md`).

### Task 3: Service control and menu entry

**Files:** Modify `sarah/service.py`, `sarah/__main__.py`; test `tests/test_service.py`, `tests/test_main.py`.

**Interfaces:**
- Produces, in `sarah/service.py`: `ServiceError`; `Status(installed, running, at_login, failed, ready: bool)`; `status(run=subprocess.run) -> Status`; `set_listening(on: bool, run=...)`; `set_at_login(on: bool, run=...)`; `restart(run=...)`; `LOCK_PATH` (moved here from `__main__`, which imports it); `listening_lock(path: Path)` (context manager yielding `bool`); `ready_marker(path: Path = READY_PATH)`; `render_menu_entry(project_dir: Path, python: Path) -> str`; `install_menu_entry() -> Path`.

- [ ] **Step 1: Failing tests** (a fake `run` records argument lists and returns canned output)

```python
def test_status_reads_one_systemctl_show():        # active/enabled/failed/not-found each mapped
def test_ready_only_when_the_marker_holds_the_main_pid():
def test_start_and_restart_clear_the_start_limit_first():
    restart(run); assert calls == [[..., "reset-failed", "sarah"], [..., "restart", "sarah"]]
    # a non-zero exit from reset-failed is ignored
def test_turning_on_writes_the_unit_when_missing():   # install, daemon-reload, then start / enable
def test_systemctl_failure_raises_with_its_message():
def test_menu_entry_quotes_a_path_with_spaces():
    assert 'Exec="/home/u/My App & Hub/.venv/bin/python" -m sarah settings' in lines
    assert "Path=/home/u/My App & Hub" in lines and "Name=SARAH Settings" in lines
def test_install_service_also_writes_the_menu_entry():
```

- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement.** `status` uses `systemctl --user show sarah -p LoadState,ActiveState,UnitFileState,MainPID`. Move the existing lock from `__main__.run` into `listening_lock` (its tests keep passing). `listen` holds `ready_marker` (`$XDG_RUNTIME_DIR/sarah.ready`, containing the PID) while the microphone is open. Escape the menu entry's `Exec` by the desktop-entry rules (`\`, `"`, `` ` ``, `$`, `%`).
- [ ] **Step 4:** Run; expected all pass. Then `desktop-file-validate` on the rendered entry: no errors.
- [ ] **Step 5: Commit** `feat: service control and menu entry`.

### Task 4: Retraining that keeps the old voice

**Files:** Modify `sarah/enroll.py`; create `sarah/trainer.py`; test `tests/test_enroll.py`, `tests/test_trainer.py`.

**Interfaces:**
- Consumes: Task 3's `status`, `set_listening`, `listening_lock`.
- Produces: `TrainingResult(voiceprint, clear: bool, missed: int)` with `.good` (`clear and missed == 0`); `train_voiceprint(mic, is_speech, embed, say=print) -> TrainingResult` (saves nothing); `run_training(...) -> bool` as now, saving only after the check; `Retraining(out_path, lock_path, service=sarah.service, microphone=Microphone, tools=..., train=train_voiceprint)` with `run(say) -> "saved" | "poor" | "cancelled" | "failed"`, `cancel()`, `finish(keep: bool)`, `has_old: bool`, `error: str`.

- [ ] **Step 1: Failing tests** (fake microphone, service and `train`)

```python
def test_nothing_is_saved_before_the_check_ends():   # mic stream breaks during the check -> no file
def test_result_counts_missed_checks():
def test_good_result_is_saved_and_listening_resumes():
def test_poor_result_waits_for_the_choice():          # no file written, service still stopped
def test_finish_keep_saves_and_finish_discard_keeps_the_old_file():   # both restart the service
def test_cancel_keeps_the_old_file_and_restarts():    # cancel() while frames are being read
def test_microphone_failure_keeps_the_old_file_and_restarts():        # run() == "failed", error set
def test_train_again_still_restarts_a_service_that_was_running():     # run, run, finish
def test_a_stopped_service_stays_stopped():
def test_another_listening_sarah_blocks_retraining():
```

- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement.** `cancel` sets an event; a microphone wrapper raises on the next frame. The "Saved to …" line moves from `train_voiceprint` to `run_training`.
- [ ] **Step 4:** Run; expected all pass.
- [ ] **Step 5: Commit** `feat: retraining keeps the old voice until accepted`.

### Task 5: Natural voices

**Files:** Create `sarah/voices.py`, `sarah/speech.py`; modify `sarah/feedback.py`, `sarah/__main__.py`, `requirements.txt`, `requirements.lock`; test `tests/test_voices.py`, `tests/test_speech.py`, `tests/test_feedback.py`, `tests/test_main.py`.

**Interfaces:**
- Consumes: `Config.voice_name`.
- Produces: `Voice(key, label, model: VoiceFile, config: VoiceFile)`, `VoiceFile(path: str, size: int, digest: str)`, `VOICES`, `DEFAULT_VOICE = "john"`, `VOICES_DIR = MODELS_DIR / "voices"`, `get_voice(key) -> Voice` (unknown gives the default), `is_installed(voice, folder) -> bool`, `download_voices(folder, fetch=..., say=print)`; `Speaker(key, folder=VOICES_DIR, load=..., output=...)` with `load() -> bool`, `say(text) -> bool`; `Feedback(voice, run=subprocess.run, speak=None)`.

Files come from `https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/<path>`, where `<path>` is `en/<locale>/<name>/medium/<locale>-<name>-medium.onnx` and `.onnx.json`. `digest` is the SHA-256 for models and `git:<blob sha1>` for the JSON files (`sha1(b"blob <size>\0" + data)`):

| Key | Voice | Model size | Model SHA-256 | JSON size | JSON blob SHA-1 |
|---|---|---|---|---|---|
| joe | en_US-joe | 63221984 | `abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2` | 6284 | `90f6ac5044e52f9353bb80d0dd61839b89d89d26` |
| john | en_US-john | 63531379 | `789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988` | 4965 | `dc2a9b58e311033bb24d6cee2d8ec5be2e8c3c9d` |
| norman | en_US-norman | 63531379 | `b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71` | 4968 | `64985a9c6620d5522c500dd42224be7998f83f39` |
| bryce | en_US-bryce | 63531379 | `dc9caa6c313199ffb5ac698b6e542fa6cba388aeaf2731e25262e33b9810aef1` | 4966 | `2cbf22d4c9358974a8fba10bf6698194b8f0716b` |
| kristin | en_US-kristin | 63531379 | `5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4` | 4968 | `e94be84ab0dc3532b4b2b48cbb1f5d4a8746bedd` |
| linda | en_US-ljspeech | 63531379 | `6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22` | 4972 | `73ecdec4f6ab17a437936652dfe3a925bb19e098` |
| cori | en_GB-cori | 63221984 | `2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995` | 6354 | `a47e8f7e69350ede18e714dd08c4c96d769b81cf` |

Labels are the spec's "Shown as" column.

- [ ] **Step 1: Failing tests** (fake catalogue with tiny files, fake `fetch`, fake Piper voice and output)

```python
def test_catalogue_has_four_male_and_three_female_voices():
def test_download_verifies_and_skips_what_is_already_there():
def test_wrong_checksum_is_rejected_and_leaves_no_file():       # VoiceDownloadError
def test_half_downloaded_file_is_fetched_again():               # wrong size -> not installed
def test_speaker_plays_each_chunk_at_its_sample_rate():
def test_speaker_returns_false_when_the_voice_is_missing_or_breaks():
def test_feedback_falls_back_to_spd_say():                      # speak returns False
def test_feedback_uses_the_natural_voice_first():               # no spd-say call
def test_setup_downloads_voices():                              # download_voices faked: no network
```

- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement.** Download to `<name>.part`, verify, then rename; keep only what verifies. `Speaker` catches every error and returns `False`; playback uses `sounddevice.RawOutputStream`, int16 mono, and returns after the audio has finished. `listen` loads the chosen voice at start and passes `speak=speaker.say`.
- [ ] **Step 4:** Run; expected all pass.
- [ ] **Step 5: Install and download (network, about 480 MB, needs the owner's yes).** `.venv/bin/pip install piper-tts==1.9.2`; pin it and the `pathvalidate` version pip chose in `requirements.txt` and the lock file; `.venv/bin/python -m sarah setup`. Expected: 7 voices verified.
- [ ] **Step 6: Real check.** Run `Speaker(key).say("Hello, this is how I will sound.")` for all seven. Expected: `True` seven times. The owner judges the sound and each male/female label.
- [ ] **Step 7: Commit** `feat: seven natural voices` (also `SECURITY.md`, `README.md` with the Cori credit, `docs/DECISIONS.md`).

### Task 6: The settings window

**Files:** Create `sarah/settings_model.py`, `sarah/settings_window.py`; modify `sarah/__main__.py`; test `tests/test_settings_model.py`, `tests/test_settings_window.py`.

**Interfaces:**
- Consumes: everything above.
- Produces: `offset_for(position: float) -> float`, `position_for(offset: float) -> float` (0 = less, 1 = more); `SettingsModel(defaults_path, user_path, voiceprint_path, apps=list_apps)` with `config() -> Config | None`, `error: str | None`, `set(key, value)`, `set_task(key, on)`, `add_alias(spoken, app_id)`, `remove_alias(spoken)`, `nicknames() -> list[tuple[str, str, str | None]]`, `reset()`, `problem() -> str | None`; `Debouncer(delay_ms, schedule, unschedule)` with `call(action)`; `build_window(app, model, service, retraining, speaker) -> Adw.ApplicationWindow`; `run_window() -> int`; subcommand `settings`.

- [ ] **Step 1: Failing tests**

```python
def test_sensitivity_maps_to_the_offset():
    assert (offset_for(0), offset_for(1)) == (0.03, -0.05); assert position_for(-0.02) == 0.625
    # offsets outside the range clamp to 0 or 1
def test_first_nickname_edit_keeps_the_default_nicknames():
def test_blank_nickname_is_refused():
def test_nickname_for_a_removed_app_has_no_name():
def test_damaged_file_is_reported_and_reset_keeps_a_copy():   # config() is None, then .bak exists
def test_problem_says_when_there_is_no_voice_training():
def test_debouncer_runs_only_the_last_call():

# test_settings_window.py: skipped without a display; fake service, retraining and speaker
def test_controls_show_the_saved_settings():
def test_a_change_is_saved_and_restarts_a_running_service_once():
def test_a_stopped_service_is_not_started_by_a_change():
def test_failed_switch_returns_to_the_real_state_and_shows_why():
def test_damaged_file_disables_controls_and_offers_reset():
def test_closing_during_retraining_cancels_it():
def test_window_says_why_sarah_cannot_start():   # problem() text shown in the banner
```

- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement the model**, then **the window**: groups and controls exactly as the spec's Window table. `systemctl`, speech and retraining run in worker threads (not daemon threads, so closing the window still restarts SARAH); results return through `GLib.idle_add`. Status refreshes every 2 s; A running service is restarted 1000 ms after the last change. Test speaks "Hello, this is how I will sound." "Applying…" shows from a change until `Status.ready` or the service stops. No restart happens during retraining, and other controls are disabled. A voice that is not installed: Test says to run `python -m sarah setup`. Poor training result: a dialog with Keep the new one / Keep the old one (only if `has_old`) / Train again.
- [ ] **Step 4:** Run; expected all pass.
- [ ] **Step 5: Look at it.** `.venv/bin/python -m sarah install-service`, then `gtk-launch org.sarah.Settings.desktop`; save a picture of the window (`Gtk.WidgetPaintable` rendered to PNG) and check it against the spec's table.
- [ ] **Step 6: Commit** `feat: SARAH Settings window` (also `README.md`, `docs/ARCHITECTURE.md`, `docs/TESTING.md`, `docs/ROADMAP.md`).

## Final checks

- [ ] `systemctl --user start sarah`; `status().ready` becomes true; change one setting six times in a row and confirm SARAH is still listening.
- [ ] The listening and login switches match `systemctl --user is-active` and `is-enabled`.
- [ ] Each control keeps its value after closing and reopening the window.
- [ ] Owner, live: the window opens from the app menu; all voices on Test; retrain from the window; "Sarah, open SARAH Settings". Record results in `docs/TESTING.md`.
