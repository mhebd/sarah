"""Retraining from the settings window: the old voice stays until the new one is accepted."""

import threading
from pathlib import Path

from sarah import service as sarah_service
from sarah.audio import Microphone, SpeechDetector
from sarah.enroll import TrainingResult, train_voiceprint
from sarah.wake import Embedder


class Cancelled(Exception):
    """The user stopped the training."""


class _Cancellable:
    """The microphone, raising on its next use once cancelled."""

    def __init__(self, mic, cancelled: threading.Event):
        self._mic, self._cancelled = mic, cancelled

    def _check(self) -> None:
        if self._cancelled.is_set():
            raise Cancelled

    def frames(self):
        for frame in self._mic.frames():
            self._check()
            yield frame

    def flush(self) -> None:
        self._check()
        self._mic.flush()


def _tools():
    return SpeechDetector(), Embedder()


class Retraining:
    """`run` blocks, so call it from a worker thread; `cancel` may come from any thread."""

    def __init__(
        self, out_path: Path, lock_path: Path, service=sarah_service,
        microphone=Microphone, tools=_tools, train=train_voiceprint,
    ):
        self._out, self._lock_path, self._service = out_path, lock_path, service
        self._microphone, self._tools, self._train = microphone, tools, train
        self._cancelled = threading.Event()
        self._busy = threading.Lock()  # makes `finish` wait for a run to end
        self._resume = False  # SARAH was listening, so start it again
        self.result: TrainingResult | None = None
        self.error = ""

    @property
    def has_old(self) -> bool:
        return self._out.exists()

    def cancel(self) -> None:
        self._cancelled.set()

    def run(self, say) -> str:
        """"saved", "poor" (call `finish` with the choice), "cancelled" or "failed"."""
        with self._busy:
            self.result, self.error = None, ""
            try:
                outcome = self._run(say)
            except Cancelled:
                outcome = "cancelled"
            except Exception as error:  # microphone, models, systemctl or disk
                self.error, outcome = str(error), "failed"
            finally:
                self._cancelled.clear()
            if outcome != "poor":
                self._restart()
            return outcome

    def _run(self, say) -> str:
        if self._service.status().running:
            self._service.set_listening(False)
            self._resume = True
        with sarah_service.listening_lock(self._lock_path) as free:
            if not free:
                raise RuntimeError("Another SARAH is listening. Stop it first.")
            is_speech, embed = self._tools()
            with self._microphone() as mic:
                result = self._train(_Cancellable(mic, self._cancelled), is_speech, embed, say=say)
        if self._cancelled.is_set():
            raise Cancelled
        self.result = result
        if not result.good:
            return "poor"
        result.voiceprint.save(self._out)
        return "saved"

    def finish(self, keep: bool) -> None:
        """Settle a poor result, and start SARAH again if it was running."""
        with self._busy:
            result, self.result = self.result, None
            try:
                if keep and result:
                    result.voiceprint.save(self._out)
            except OSError as error:
                self.error = str(error)
            self._restart()

    def _restart(self) -> None:
        if not self._resume:
            return
        self._resume = False
        try:
            self._service.set_listening(True)
        except sarah_service.ServiceError as error:
            self.error = f"SARAH could not be started again: {error}"
