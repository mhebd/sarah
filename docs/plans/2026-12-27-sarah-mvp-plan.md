# SARAH MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** "Hey Sarah, open Claude desktop" opens the app, offline.

**Architecture:** One Python process. A voice-trained wake detector runs all the time; after a wake, faster-whisper transcribes the command and the matched desktop app is launched. Each module takes its collaborators as arguments, so tests run without a microphone.

**Tech Stack:** Python 3.12, openWakeWord speech embeddings (ONNX), faster-whisper `base.en`, sounddevice, PyGObject (system), pytest, systemd user service.

**Spec:** [../specs/2026-12-27-sarah-mvp-design.md](../specs/2026-12-27-sarah-mvp-design.md)

## Global Constraints

- GNOME on Wayland, Python 3.12, CPU only.
- No audio written to disk or sent anywhere (computer-generated test audio in pytest's `tmp_path` is allowed). No network use while running; downloads happen only in `setup`.
- Launch only desktop-menu apps, with an argument list. Never `shell=True`.
- Transcripts and voiceprint values are never logged.
- Audio is 16 kHz, mono, int16, in frames of 1280 samples (80 ms).
- Tests use no microphone, launch no app, use no network.
- The project path may contain spaces and `&`. Quote it in shell commands, and use `.venv/bin/python -m pip` and `-m pytest`, not the scripts in `.venv/bin`.
- `sudo` commands are run by the user, never by an agent.

## Review Focus

1. A pause between "Hey Sarah" and "open …" → the app still opens (test in Task 7).
2. App names containing filler words, such as "Remote Desktop" → matched by the full name (Task 1).
3. A spoken name that fits several apps → nothing is launched, no guess (Task 1).
4. Stopping or restarting SARAH must not close the apps it opened (Task 8).
5. A damaged voiceprint or config file → a popup saying what to do, not a silent crash loop (Tasks 4 and 8).

## Files

```
sarah/__init__.py  __main__.py  config.py  apps.py  intent.py  audio.py
      wake.py  enroll.py  stt.py  feedback.py  assistant.py  service.py
tests/test_config.py  test_apps.py  test_intent.py  test_audio.py  test_wake.py
      test_enroll.py  test_stt.py  test_feedback.py  test_assistant.py  test_service.py
config.toml  requirements.txt  requirements-nodeps.txt  requirements.lock  pytest.ini
```

User data lives outside the repo: `~/.config/sarah/voiceprint.npz`, `~/.local/share/sarah/models/`.

---

### Task 1: Setup, config and opening apps from typed text (M1)

**Files:** Create `requirements.txt`, `requirements-nodeps.txt`, `pytest.ini`, `config.toml`, `sarah/__init__.py`, `sarah/config.py`, `sarah/apps.py`, `sarah/__main__.py`, `tests/test_config.py`, `tests/test_apps.py`

**Interfaces (produces):**
- `config.Config`, frozen dataclass: `voice: bool = True`, `allow_plain_sarah: bool = False`, `threshold_offset: float = 0.0`, `command_timeout_s: float = 5.0`, `silence_s: float = 0.8`, `max_command_s: float = 8.0`, `match_cutoff: float = 0.75`, `aliases: dict[str, str]` (spoken name → desktop id)
- `config.load_config(path: Path) -> Config`; missing file gives defaults; bad TOML, unknown key or wrong type raises `config.ConfigError` naming the problem
- `apps.App(id: str, name: str)`, frozen dataclass
- `apps.list_apps() -> list[App]`: `Gio.AppInfo.get_all()` filtered by `should_show()`; import `gi` inside the function
- `apps.match_app(spoken: str, apps: list[App], aliases: dict[str, str], cutoff: float) -> App | None`
- `apps.launch(app: App, run=subprocess.run) -> bool`

- [ ] **Step 1: Ask the user to install system packages**

```bash
sudo apt install python3.12-venv libportaudio2 espeak-ng
```

- [ ] **Step 2: Write the requirement files**

`requirements.txt` (versions listed on PyPI on 2026-12-27; if one has no Python 3.12 build, take the newest that has and note it in DECISIONS.md):

```
numpy==2.5.5
onnxruntime==1.32.0
scipy==1.18.1
scikit-learn==1.10.0
requests==2.34.2
tqdm==4.70.2
faster-whisper==1.2.1
sounddevice==0.5.6
pytest==9.2.0
```

`requirements-nodeps.txt`: `openwakeword==0.6.0`. It is installed without dependencies because its metadata asks for `tflite-runtime`, which is not used here.

- [ ] **Step 3: Create the environment**

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install --no-deps -r requirements-nodeps.txt
.venv/bin/python -m pip freeze --local > requirements.lock
```

Run: `.venv/bin/python -c "import openwakeword.utils, gi, faster_whisper, sounddevice"`
Expected: no error. `pytest.ini` sets `testpaths = tests` and `pythonpath = .`.

- [ ] **Step 4: Write failing tests**

```python
# tests/test_apps.py
APPS = [App("com.anthropic.Claude.desktop", "Claude"),
        App("google-chrome.desktop", "Google Chrome"),
        App("code.desktop", "Visual Studio Code"),
        App("remmina.desktop", "Remote Desktop"),
        App("gnome-control-center.desktop", "Settings"),
        App("a.desktop", "Text Editor"), App("b.desktop", "Image Editor")]

def find(spoken, aliases=None):
    found = match_app(spoken, APPS, aliases or {}, 0.75)
    return found.id if found else None

def test_exact_and_case():          assert find("CLAUDE") == "com.anthropic.Claude.desktop"
def test_filler_word_dropped():     assert find("claude desktop") == "com.anthropic.Claude.desktop"
def test_full_name_wins():          assert find("remote desktop") == "remmina.desktop"
def test_one_word_of_name():        assert find("chrome") == "google-chrome.desktop"
def test_near_miss():               assert find("setings") == "gnome-control-center.desktop"
def test_alias():                   assert find("vs code", {"vs code": "code.desktop"}) == "code.desktop"
def test_ambiguous_launches_nothing():  assert find("editor") is None
def test_unknown():                 assert find("photoshop") is None
def test_alias_to_missing_app():    assert find("web", {"web": "gone.desktop"}) is None

def test_launch_uses_argument_list():
    calls = []
    def run(argv, **kw):
        calls.append((argv, kw)); return SimpleNamespace(returncode=0)
    assert launch(APPS[0], run=run) is True
    assert calls[0][0] == ["gtk-launch", "com.anthropic.Claude.desktop"]
    assert not calls[0][1].get("shell")

def test_launch_failure():
    assert launch(APPS[0], run=lambda a, **k: SimpleNamespace(returncode=1)) is False
```

`tests/test_config.py`: missing file → `Config()`; `voice = false` and an `[aliases]` table are read; `voise = false` raises `ConfigError` containing `voise`; `voice = "no"` raises `ConfigError`; broken TOML raises `ConfigError`.

- [ ] **Step 5: Run** `.venv/bin/python -m pytest -q` — Expected: FAIL (modules missing)

- [ ] **Step 6: Implement `config.py` and `apps.py`**

Matching order on normalised text (casefold, punctuation to spaces): alias, exact name, name with spaces removed; then the same three with `app`, `application`, `desktop` removed; then all spoken words contained in exactly one name; then `difflib.SequenceMatcher` ratio ≥ `cutoff`, only if the best beats the second by 0.05. `launch` runs with stdout and stderr to `DEVNULL` and a 10 s timeout; a timeout returns False.

- [ ] **Step 7: Add `python -m sarah open "<words>"`** (argparse subcommand: match, launch, print the app name or "not found", exit 1 if not found). `config.toml` holds every field at its default, with commented alias examples.

- [ ] **Step 8: Run tests** — Expected: PASS. Then run `.venv/bin/python -m sarah open "claude desktop"` — Expected: Claude opens.

- [ ] **Step 9: Commit** — `git commit -m "feat: open apps from typed text"`

---

### Task 2: Command parsing

**Files:** Create `sarah/intent.py`, `tests/test_intent.py`

**Interfaces (produces):** `intent.Parsed(kind: Literal["open", "only_wake", "other"], name: str = "")`, `intent.parse(text: str) -> Parsed`

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.parametrize("text,expected", [
    ("Hey Sarah, open Claude desktop.",  Parsed("open", "claude desktop")),
    ("Sara launch the Google Chrome please", Parsed("open", "google chrome")),
    ("so anyway. Hey Sarah start settings", Parsed("open", "settings")),
    ("Sarah, can you open Claude for me?", Parsed("open", "claude")),
    ("open files",                       Parsed("open", "files")),
    ("Hey Sarah.",                       Parsed("only_wake")),
    ("",                                 Parsed("only_wake")),
    ("Sarah open",                       Parsed("other")),
    ("Sarah what time is it",            Parsed("other")),
    ("Sarah don't open Claude",          Parsed("other")),
])
def test_parse(text, expected):
    assert parse(text) == expected
```

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_intent.py -q` — Expected: FAIL
- [ ] **Step 3: Implement `parse`**: drop everything up to the last of `sarah`, `sara`, `serah`; drop a leading `please`, `can you`, `could you`; the next word must be `open`, `launch` or `start`; remove `please`, `the`, `for me` from the name. A lone `hey` counts as `only_wake`.
- [ ] **Step 4: Run** — Expected: PASS
- [ ] **Step 5: Commit** — `git commit -m "feat: parse open commands"`

---

### Task 3: Microphone, speech detection and model download

**Files:** Create `sarah/audio.py`, `tests/test_audio.py`; modify `sarah/__main__.py`

**Interfaces (produces):**
- `audio.SAMPLE_RATE = 16000`, `audio.FRAME = 1280`
- `audio.RingBuffer(seconds: float)` with `add(frame: np.ndarray)`, `get() -> np.ndarray`, `clear()`
- `audio.Microphone()`: context manager; `frames() -> Iterator[np.ndarray]`; `flush()` drops queued frames
- `audio.SpeechDetector(vad=None, threshold: float = 0.5)`; `__call__(frame) -> bool`; default `vad` is `openwakeword.VAD()`, called as `vad.predict(frame, frame_size=640)`

- [ ] **Step 1: Write failing tests**: a `RingBuffer(0.16)` given three frames returns the last two joined, dtype int16; `get()` on an empty buffer has length 0; `SpeechDetector` with a fake vad returning 0.6 gives True and 0.4 gives False.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_audio.py -q` — Expected: FAIL
- [ ] **Step 3: Implement.** `Microphone` uses `sounddevice.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1280)` feeding a `queue.Queue`. No frame arriving for 5 s raises `audio.MicrophoneError`.
- [ ] **Step 4: Add `python -m sarah setup`**: `openwakeword.utils.download_models(model_names=["hey_jarvis_v0.1"])` (brings the embedding, melspectrogram and VAD files), then `WhisperModel("base.en", device="cpu", compute_type="int8", download_root=<models dir>)`.
- [ ] **Step 5: Run tests** — PASS. Run `.venv/bin/python -m sarah setup` (tell the user the download size shown first) — Expected: finishes without error.
- [ ] **Step 6: Commit** — `git commit -m "feat: microphone, speech detection and model setup"`

---

### Task 4: Wake matching

**Files:** Create `sarah/wake.py`, `tests/test_wake.py`

**Interfaces (produces):**
- `wake.PHRASES = ("hey sarah", "sarah")`, `wake.WINDOW_S = 2.0`
- `wake.subsequence_distance(template: np.ndarray, live: np.ndarray, end_slack: int = 4) -> float`, arrays shaped `(frames, 96)`
- `wake.calibrate_threshold(positive: list[float], negative: list[float]) -> tuple[float, bool]`
- `wake.Voiceprint(templates: dict[str, list[np.ndarray]], thresholds: dict[str, float])` with `save(path)` and `load(path)`; `load` raises `wake.VoiceprintError`
- `wake.Embedder()`; `__call__(audio: np.ndarray) -> np.ndarray` using `AudioFeatures(inference_framework="onnx").embed_clips(audio[None, :])[0]`
- `wake.WakeDetector(voiceprint, embed, phrases: list[str], threshold_offset: float = 0.0)`; `process(frame, is_speech: bool) -> str | None`; `reset()`; `last_scores: dict[str, float]`

- [ ] **Step 1: Write failing tests** (random unit vectors from a seeded generator stand in for embeddings)
  - a template found exactly at the end of `live` → distance < 1e-6
  - the same template stretched by repeating frames → distance < 0.05
  - unrelated noise → distance > 0.5
  - the template at the start of `live`, followed by 20 noise frames → distance > 0.5
  - `calibrate_threshold([0.9]*8, [0.5, 0.6]) == (0.75, True)`; `calibrate_threshold([0.6]*8, [0.8])` → `(0.81, False)` (approx)
  - save then load returns equal arrays, and the file mode is `0o600`
  - loading a missing file, or one holding `b"junk"`, raises `VoiceprintError`
  - `WakeDetector` with a fake `embed` returns the phrase on a match with `is_speech=True`, `None` with no speech in the last 0.5 s, `None` for a phrase not in `phrases`, and `None` right after `reset()`
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_wake.py -q` — Expected: FAIL
- [ ] **Step 3: Implement.** Score = `1 - distance`. `calibrate_threshold`: `low` = 10th percentile of positive, `high` = max negative; midpoint and True if `low > high`, else `high + 0.01` and False. The detector keeps a 2 s ring buffer and wakes when score ≥ threshold + offset. Store with `np.savez` through a file opened 0600 (directory 0700); load with `allow_pickle=False`. The distance:

```python
def subsequence_distance(template, live, end_slack=4):
    t = template / np.linalg.norm(template, axis=1, keepdims=True)
    l = live / np.linalg.norm(live, axis=1, keepdims=True)
    cost = 1.0 - t @ l.T
    acc = np.empty_like(cost)
    steps = np.ones(cost.shape)
    acc[0] = cost[0]                      # the phrase may start anywhere
    for i in range(1, len(t)):
        for j in range(len(l)):
            prev = [(acc[i-1, j], steps[i-1, j])]
            if j:
                prev += [(acc[i-1, j-1], steps[i-1, j-1]), (acc[i, j-1], steps[i, j-1])]
            total, n = min(prev, key=lambda p: p[0] / p[1])
            acc[i, j], steps[i, j] = total + cost[i, j], n + 1
    end = acc[-1] / steps[-1]
    return float(end[-end_slack:].min())  # and must end just now
```

- [ ] **Step 4: Run** — Expected: PASS
- [ ] **Step 5: Commit** — `git commit -m "feat: voice-trained wake matching"`

---

### Task 5: Voice training, then measure (M2 gate)

**Files:** Create `sarah/enroll.py`, `tests/test_enroll.py`; modify `sarah/__main__.py`

**Interfaces:**
- Consumes: `Microphone`, `SpeechDetector`, `Embedder`, `Voiceprint`, `calibrate_threshold`, `WakeDetector`
- Produces: `enroll.capture_phrase(frames: Iterator[np.ndarray], is_speech) -> np.ndarray | None`, `enroll.run_training(mic, is_speech, embed, out_path: Path, say=print) -> bool`

- [ ] **Step 1: Write failing tests** with fake frames and a fake `is_speech`: a 0.8 s utterance comes back with 0.4 s before it and 0.1 s after (±1 frame); an utterance under 0.3 s or over 2.5 s gives `None`; `run_training` with fakes asks again after a `None`, collects 8 of each phrase, writes a voiceprint with both thresholds, and returns False when background scores reach the sample scores.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_enroll.py -q` — Expected: FAIL
- [ ] **Step 3: Implement.** A phrase ends after 0.4 s of silence. Positive scores: each sample, zero-padded in front to 2 s, against the other samples of its phrase. Negative scores: every frame of 30 s of background talk. Then 3 live tries per phrase, printing recognised or not. Prompts are printed, not spoken.
- [ ] **Step 4: Add `python -m sarah train` and `python -m sarah wake-test`** (prints time, phrase and score for each wake, and nothing about what was said).
- [ ] **Step 5: Run tests** — Expected: PASS
- [ ] **Step 6: Commit** — `git commit -m "feat: live voice training"`
- [ ] **Step 7: Measure with the user. Stop here until it is done.** The user runs `train`, then `wake-test`: 10 tries of "Hey Sarah, open Claude" said in one breath, 10 of "Sarah, …" (with `allow_plain_sarah = true`), and one hour of TV or music. Record in `docs/TESTING.md`. Target: ≥ 9/10 and ≤ 1 false wake per hour.
  - Only "Hey Sarah" passes → leave `allow_plain_sarah = false`.
  - "Hey Sarah" fails after trying `threshold_offset` → stop, tell the user, and plan the fallback detector (find "Sarah" in transcribed speech) behind the same `process` / `reset` interface.

---

### Task 6: Speech to text and feedback

**Files:** Create `sarah/stt.py`, `sarah/feedback.py`, `tests/test_stt.py`, `tests/test_feedback.py`

**Interfaces (produces):**
- `stt.build_hotwords(apps: list[App], aliases: dict[str, str], limit: int = 600) -> str`: "Sarah", then alias names, then app names, whole names only
- `stt.Transcriber(download_root: Path, hotwords: str)`; `transcribe(audio: np.ndarray) -> str`
- `feedback.Feedback(voice: bool, run=subprocess.run)`; `notify(message: str)`, `say(message: str)` (popup, plus speech if `voice`)

- [ ] **Step 1: Write failing tests**: hotwords start with "Sarah", stay within the limit and cut no name in half; `notify` calls `["notify-send", "--app-name=SARAH", "--", "SARAH", msg]`; `say` also calls `["spd-say", "--wait", "--", msg]`; with `voice=False` only the popup; a missing program (`FileNotFoundError`) raises nothing. One test transcribes `espeak-ng -w <tmp_path>/c.wav "open settings"` resampled to 16 kHz and asserts `"settings" in result.lower()`; skip it if the model or `espeak-ng` is missing.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_stt.py tests/test_feedback.py -q` — Expected: FAIL
- [ ] **Step 3: Implement.** Model loaded once with `local_files_only=True`; transcribe `audio.astype(np.float32) / 32768.0` with `language="en"`, `beam_size=1`, `hotwords=...`; join the segment texts (the generator does the work).
- [ ] **Step 4: Run** — Expected: PASS
- [ ] **Step 5: Commit** — `git commit -m "feat: speech to text and feedback"`

---

### Task 7: Main loop (M3)

**Files:** Create `sarah/assistant.py`, `tests/test_assistant.py`; modify `sarah/__main__.py`

**Interfaces:**
- Consumes: `WakeDetector.process/reset`, `SpeechDetector`, `Transcriber.transcribe`, `intent.parse`, `match_app`, `launch`, `Feedback`, `Config`
- Produces: `assistant.Assistant(wake, is_speech, transcribe, find_app: Callable[[str], App | None], launch: Callable[[App], bool], feedback, flush: Callable[[], None], config)`; `feed(frame)`; `state: Literal["idle", "capturing"]`

- [ ] **Step 1: Write failing tests** with fakes and time counted in frames:
  - wake then speech then silence → `launch` called once, `say("Opening Claude")`, state idle, `flush` and `wake.reset` called
  - the audio given to `transcribe` includes frames fed **before** the wake fired (2 s pre-roll)
  - transcripts `["Hey Sarah", "Hey Sarah open Claude"]` with a 1.5 s pause → still capturing after the first, Claude launched after the second
  - wake, then silence for `command_timeout_s` → idle, nothing said
  - unknown app → `say("I couldn't find photoshop")`, no launch
  - `launch` returns False → `say("I couldn't open Claude")`
  - non-command → `notify("Heard: …")`, no `say`
  - speech that never stops → transcribed at `max_command_s`
  - `capsys` and `caplog` contain no transcript text
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_assistant.py -q` — Expected: FAIL
- [ ] **Step 3: Implement.** Idle keeps a 2 s ring buffer and calls `wake.process`; on a wake the capture starts with that buffer. Capture ends after `silence_s` of silence or `max_command_s`. An `only_wake` result keeps capturing until `command_timeout_s` since the wake, and needs new speech before transcribing again.
- [ ] **Step 4: Make `python -m sarah` run it** (`run` is the default subcommand): load config, voiceprint and apps; re-read the app list on each command, so new installs are found.
- [ ] **Step 5: Run all tests** — Expected: PASS. User check: "Hey Sarah, open Claude desktop" opens Claude.
- [ ] **Step 6: Commit** — `git commit -m "feat: spoken command opens the app"`

---

### Task 8: Start at login and failure handling (M4)

**Files:** Create `sarah/service.py`, `tests/test_service.py`; modify `sarah/__main__.py`, `README.md`, `CHANGELOG.md`, `docs/TESTING.md`

**Interfaces (produces):** `service.render_unit(project_dir: Path, python: Path) -> str`, `service.install() -> Path`

- [ ] **Step 1: Write failing tests** with `project_dir = Path("/home/u/My App & Hub")`: the unit has `ExecStart="/home/u/My App & Hub/.venv/bin/python" -m sarah`, `WorkingDirectory=/home/u/My App & Hub` (no quotes), `KillMode=process`, `Restart=on-failure`, `RestartSec=5`, `Environment=HF_HUB_OFFLINE=1`, `After=graphical-session.target`, `PartOf=graphical-session.target`, `WantedBy=graphical-session.target`. In `tests/test_assistant.py`: `run` with a damaged voiceprint or config calls `notify` with a message naming `python -m sarah train` or the config problem, and exits 0 so systemd does not loop.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q` — Expected: FAIL
- [ ] **Step 3: Implement**, plus `python -m sarah install-service`, which writes `~/.config/systemd/user/sarah.service` and prints the `systemctl --user enable --now sarah` command. Microphone and model failures notify the reason and exit 1, so systemd restarts.
- [ ] **Step 4: Run tests** — Expected: PASS
- [ ] **Step 5: Check the unit** with `systemd-analyze --user verify ~/.config/systemd/user/sarah.service` — Expected: no errors
- [ ] **Step 6: Live acceptance with the user**: every row of the live table in `docs/TESTING.md`, plus: apps SARAH opened survive `systemctl --user restart sarah`, and a Flatpak app opens when asked from the service.
- [ ] **Step 7: Update the README status and commands, and CHANGELOG. Commit** — `git commit -m "feat: run at login"`
