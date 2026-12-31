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


def test_a_popup_may_hold_more_than_is_said():
    calls, run = recorder()
    Feedback(True, run=run).say("I couldn't save the note", popup="I couldn't save the note: buy milk")
    assert [argv[-1] for argv in calls] == ["I couldn't save the note: buy milk", "I couldn't save the note"]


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


class Button:
    def __init__(self):
        self.shown, self.closed = [], False

    def show(self, popup, heard, without, yes=None):
        self.shown.append((popup, heard, without, yes))

    def close(self):
        self.closed = True


@pytest.mark.parametrize("language,label,body", [
    ("en", "Teach", "Heard: <b>mix</b>"), ("bn", "শেখান", "শুনেছি: <b>mix</b>"),
])
def test_what_was_heard_gets_a_teach_button(language, label, body):
    calls, run = recorder()
    button = Button()
    feedback = Feedback(False, run=run, language=language, teach_button=button)
    feedback.notify("Heard: <b>mix</b>", teach="<b>mix</b>")
    [(popup, heard, without, yes)] = button.shown
    assert popup == ["notify-send", "--app-name=SARAH", f"--action=teach={label}", "--", "SARAH", body]
    assert heard == "<b>mix</b>" and yes is None and calls == []
    without()  # no button to be had: the popup as it was
    assert calls == [["notify-send", "--app-name=SARAH", "--", "SARAH", body]]
    feedback.close()
    assert button.closed


def test_other_popups_have_no_button():
    calls, run = recorder()
    button = Button()
    feedback = Feedback(False, run=run, teach_button=button)
    feedback.notify("Ignored, no 'Sarah' heard: mix song")
    feedback.say("I couldn't find photoshop")
    assert button.shown == [] and len(calls) == 2


def test_without_a_button_what_was_heard_is_a_plain_popup():
    calls, run = recorder()
    feedback = Feedback(False, run=run)
    feedback.notify("Heard: mix", teach="mix")
    feedback.close()
    assert calls == [["notify-send", "--app-name=SARAH", "--", "SARAH", "Heard: mix"]]


def popup(body):
    return ["notify-send", "--app-name=SARAH", "--urgency=critical", "--", "SARAH", body]


def test_a_reminder_stays_on_the_screen_and_is_spoken():
    calls, run = recorder()
    Feedback(True, run=run, popup_on_open=False).remind(["Reminder: eat"])
    assert calls == [popup("Reminder: eat"), ["spd-say", "--wait", "--", "Reminder: eat"]]


def test_a_reminder_has_its_popup_with_the_voice_off():
    calls, run = recorder()
    Feedback(False, run=run).remind(["Reminder: eat", "Reminder: sleep"])
    assert calls == [popup("Reminder: eat"), popup("Reminder: sleep")]


def test_many_reminders_share_a_popup_and_only_the_first_are_spoken():
    calls, run = recorder()
    spoken = []
    messages = [f"Reminder: {n}" for n in range(8)]
    Feedback(True, run=run, speak=lambda m: spoken.append(m) or True).remind(messages)
    assert calls == [popup("\n".join(messages))]
    assert spoken == [*messages[:3], "5 more reminders are on the screen"]


def test_reminders_are_translated_one_by_one():
    calls, run = recorder()
    spoken = []
    Feedback(True, run=run, speak=lambda m: spoken.append(m) or True, language="bn").remind(
        [f"Reminder: {n}" for n in range(6)]
    )
    assert calls[0][-1].split("\n")[0] == "রিমাইন্ডার: 0"
    assert spoken[-1] == "আরও ৩টি রিমাইন্ডার স্ক্রিনে আছে"


def test_a_question_has_a_yes_button_beside_teach():
    button = Button()
    answer = lambda: None  # noqa: E731
    feedback = Feedback(True, run=recorder()[1], teach_button=button, language="bn")
    feedback.notify("Did you mean: maximize Terminal?", teach="mix", yes=answer)
    [(popup, heard, _, yes)] = button.shown
    assert popup[2:4] == ["--action=yes=হ্যাঁ", "--action=teach=শেখান"]
    assert popup[-1] == "আপনি কি বলতে চেয়েছেন: maximize Terminal?"
    assert (heard, yes) == ("mix", answer)
