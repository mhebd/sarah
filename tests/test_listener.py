from types import SimpleNamespace

from sarah.audio import PANEL_IGNORED
from sarah.listener import Listener


def rig(steps, hide=True, shown=True):
    """Each step is a change to the tray, made just before one frame arrives."""
    tray = SimpleNamespace(shown=shown, off=False)
    opened, heard, flushed = [], [], []
    queue = iter(steps)

    class Mic:
        def __init__(self, label=None):
            self.label = label

        def __enter__(self):
            opened.append(self.label)
            return self

        def __exit__(self, *exc):
            pass

        def frames(self):
            for number, change in enumerate(queue):
                tray.__dict__.update(change)
                yield number

        def flush(self):
            flushed.append(self.label)

    listener = Listener(tray, hide, microphone=Mic)

    def feed(frame):
        heard.append(frame)
        listener.flush()

    started = []
    listener.run(feed, opened=lambda: started.append(1))
    return opened, heard, flushed, started


def test_hides_the_icon_only_when_asked_and_the_tray_shows():
    assert rig([{}])[0] == [PANEL_IGNORED]
    assert rig([{}], hide=False)[0] == [None]
    assert rig([{}], shown=False)[0] == [None]


def test_reopens_the_microphone_as_the_tray_goes_and_returns():
    opened, heard, flushed, started = rig([{}, {"shown": False}, {}, {"shown": True}, {}])
    assert opened == [PANEL_IGNORED, None, PANEL_IGNORED]
    assert len(heard) == 5  # no frame is dropped by the listener
    assert started == [1]  # announced once, not at each reopening
    assert flushed[-1] == PANEL_IGNORED  # flush reaches the microphone in use


def test_the_tray_does_not_matter_with_the_setting_off():
    assert rig([{}, {"shown": False}, {"shown": True}], hide=False)[0] == [None]


def test_turning_off_from_the_tray_stops_listening():
    opened, heard, _, _ = rig([{}, {"off": True}, {}, {}])
    assert opened == [PANEL_IGNORED] and len(heard) == 2
