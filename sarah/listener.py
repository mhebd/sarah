"""The microphone while SARAH runs, labelled so that the panel icon hides or shows."""

from sarah.audio import PANEL_IGNORED, Microphone


class Listener:
    """Hides the desktop's microphone icon only while SARAH's own tray icon is showing."""

    def __init__(self, tray, hide: bool, microphone=Microphone):
        self._tray, self._hide, self._microphone = tray, hide, microphone
        self._mic = None

    def _hidden(self) -> bool:
        return self._hide and self._tray.shown

    def flush(self) -> None:
        self._mic.flush()

    def run(self, feed, opened=lambda: None) -> None:
        """Feed frames until the tray says off. The label cannot change on an open
        microphone, so it is opened again when the icon should appear or disappear."""
        announced = False
        while not self._tray.off:
            hidden = self._hidden()
            with self._microphone(label=PANEL_IGNORED if hidden else None) as mic:
                self._mic = mic
                if not announced:
                    opened()
                    announced = True
                for frame in mic.frames():
                    feed(frame)
                    if self._tray.off or self._hidden() != hidden:
                        break
                else:
                    return
