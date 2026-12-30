import pytest

from sarah.feedback import Feedback


def recorder():
    calls = []
    return calls, lambda argv, **kwargs: calls.append(argv)


def test_notify_shows_a_popup():
    calls, run = recorder()
    Feedback(True, run=run).notify("hello")
    assert calls == [["notify-send", "--app-name=SARAH", "--", "SARAH", "hello"]]


def test_say_shows_and_speaks():
    calls, run = recorder()
    Feedback(True, run=run).say("Opening Claude")
    assert calls[1] == ["spd-say", "--wait", "--", "Opening Claude"]
    assert calls[0][0] == "notify-send"


def test_say_is_silent_when_voice_is_off():
    calls, run = recorder()
    Feedback(False, run=run).say("Opening Claude")
    assert [argv[0] for argv in calls] == ["notify-send"]


def test_a_missing_program_is_not_fatal():
    def run(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    Feedback(True, run=run).say("hello")


def test_feedback_uses_the_natural_voice_first():
    calls, run = recorder()
    spoken = []
    Feedback(True, run=run, speak=lambda m: spoken.append(m) or True).say("Opening Claude")
    assert spoken == ["Opening Claude"]
    assert [argv[0] for argv in calls] == ["notify-send"]


def test_feedback_falls_back_to_spd_say():
    calls, run = recorder()
    Feedback(True, run=run, speak=lambda m: False).say("Opening Claude")
    assert [argv[0] for argv in calls] == ["notify-send", "spd-say"]


def test_voice_off_silences_the_natural_voice_too():
    calls, run = recorder()
    Feedback(False, run=run, speak=lambda m: (_ for _ in ()).throw(AssertionError)).say("hi")
    assert [argv[0] for argv in calls] == ["notify-send"]


@pytest.mark.parametrize(
    "voice,popup,programs",
    [
        (True, True, ["notify-send", "spd-say"]),
        (True, False, ["spd-say"]),
        (False, False, []),
    ],
)
def test_popup_for_an_opened_app_can_be_switched_off(voice, popup, programs):
    calls, run = recorder()
    Feedback(voice, run=run, popup_on_open=popup).opened("Opening Claude")
    assert [argv[0] for argv in calls] == programs


def test_other_popups_stay_with_the_opening_popup_off():
    calls, run = recorder()
    feedback = Feedback(False, run=run, popup_on_open=False)
    feedback.say("I couldn't find photoshop")
    feedback.notify("Heard: what time is it")
    assert [argv[0] for argv in calls] == ["notify-send", "notify-send"]


def test_bangla_replies_are_shown_and_spoken():
    calls, run = recorder()
    spoken = []
    feedback = Feedback(True, run=run, speak=lambda m: spoken.append(m) or True, language="bn")
    feedback.opened("Opening Google Chrome")
    feedback.say("Terminal isn't open")
    feedback.notify("Heard: what time is it")
    assert spoken == ["Google Chrome খুলছি", "Terminal খোলা নেই"]
    assert [argv[-1] for argv in calls] == [*spoken, "শুনেছি: what time is it"]


def test_the_built_in_voice_is_told_the_language():
    calls, run = recorder()
    Feedback(True, run=run, language="bn").say("Opening Claude")
    assert calls[1] == ["spd-say", "--wait", "--language", "bn", "--", "Claude খুলছি"]


def test_chime_plays_a_fixed_sound():
    calls, run = recorder()
    Feedback(False, run=run).chime()
    assert calls == [["canberra-gtk-play", "--id=alarm-clock-elapsed"]]


def test_a_missing_sound_player_is_not_fatal():
    def run(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    Feedback(True, run=run).chime()
