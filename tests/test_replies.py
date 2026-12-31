import ast
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import sarah
from sarah import battery, desktop, facts, media, notes, reminders, sound, sums
from sarah.assistant import NO_EXTENSION
from sarah.replies import in_language
from sarah.tasks import TASKS
from sarah.timers import Timers
from sarah.windows import NO_DISPLAY, ONLY_PRIMARY


@pytest.mark.parametrize(
    "english,bangla",
    [
        ("Opening Terminal", "Terminal খুলছি"),
        ("Moving this window", "এই উইন্ডো সরাচ্ছি"),
        ("Closing Google Chrome", "Google Chrome বন্ধ করছি"),
        ("I couldn't find photoshop", "photoshop খুঁজে পাইনি"),
        ("I couldn't find the window of Files", "Files অ্যাপের উইন্ডো খুঁজে পাইনি"),
        ("I couldn't maximize Files", "Files ম্যাক্সিমাইজ করতে পারিনি"),
        ("This window is already maximized", "এই উইন্ডো আগে থেকেই ম্যাক্সিমাইজ করা"),
        ("There is no window to restore", "ফিরিয়ে আনার মতো কোনো উইন্ডো নেই"),
        ("Making Terminal small", "Terminal ছোট করছি"),
        ("Making this window small", "এই উইন্ডো ছোট করছি"),
        ("Switching to Google Chrome", "Google Chrome অ্যাপে যাচ্ছি"),
        ("Showing the desktop", "ডেস্কটপ দেখাচ্ছি"),
        ("Going to workspace 2", "২ নম্বর ওয়ার্কস্পেসে যাচ্ছি"),
        ("Going to workspace 10", "১০ নম্বর ওয়ার্কস্পেসে যাচ্ছি"),
        ("Going to the next workspace", "পরের ওয়ার্কস্পেসে যাচ্ছি"),
        ("Going to the previous workspace", "আগের ওয়ার্কস্পেসে যাচ্ছি"),
        ("Terminal is minimized", "Terminal মিনিমাইজ করা আছে"),
        ("Terminal is already minimized", "Terminal আগে থেকেই মিনিমাইজ করা"),
        ("Terminal is not minimized or maximized", "Terminal মিনিমাইজ বা ম্যাক্সিমাইজ করা নেই"),
        ("This window is already small", "এই উইন্ডো আগে থেকেই ছোট"),
        ("There is no window to make small", "ছোট করার মতো কোনো উইন্ডো নেই"),
        ("I couldn't make this window small", "এই উইন্ডো ছোট করতে পারিনি"),
        ("I couldn't move Files", "Files সরাতে পারিনি"),
        ("I couldn't switch to Files", "Files অ্যাপে যেতে পারিনি"),
        ("I couldn't switch workspaces", "ওয়ার্কস্পেস বদলাতে পারিনি"),
        ("There is no other workspace there", "ওদিকে আর কোনো ওয়ার্কস্পেস নেই"),
        ("Opening 2048", "2048 খুলছি"),  # a number in an app's name is left alone
        # what was heard is repeated whole, however much it looks like a reply
        ("Heard: what is minimized", "শুনেছি: what is minimized"),
        ("Heard: the shop isn't open", "শুনেছি: the shop isn't open"),
    ],
)
def test_bangla(english, bangla):
    assert in_language("bn", english) == bangla
    assert in_language("en", english) == english


def test_an_app_name_is_kept_as_it_is():
    assert in_language("bn", "Opening Opening {0} \\1 Notes") == "Opening {0} \\1 Notes খুলছি"


@pytest.mark.parametrize(
    "fixed", [NO_EXTENSION, NO_DISPLAY, ONLY_PRIMARY, *(task.off_reply for task in TASKS if task.off_reply)]
)
def test_every_fixed_reply_is_translated(fixed):
    said = in_language("bn", fixed)
    assert said != fixed and any("\u0980" <= char <= "\u09ff" for char in said)


def test_an_unknown_message_stays_as_it_is():
    assert in_language("bn", "Something new") == "Something new"


def bangla_only(reply):
    """A reply that holds no name is all Bangla: no English word or digit is left in it."""
    said = in_language("bn", reply)
    assert any("\u0980" <= char <= "\u09ff" for char in said), f"no Bangla for: {reply}"
    assert not any(char.isascii() and char.isalnum() for char in said), f"English left in: {reply} -> {said}"


@pytest.mark.parametrize(
    "english,bangla",
    [
        ("Muted", "সাউন্ড মিউট করেছি"),
        ("Unmuted", "সাউন্ড আবার চালু করেছি"),
        ("Volume 50 percent", "ভলিউম ৫০ শতাংশ"),
        ("Brightness 100 percent", "ব্রাইটনেস ১০০ শতাংশ"),
        ("Next track", "পরেরটা চালাচ্ছি"),
        ("Dark mode is on", "ডার্ক মোড চালু করেছি"),
        ("Dark mode is off", "ডার্ক মোড বন্ধ করেছি"),
        ("Do not disturb is on", "ডু নট ডিস্টার্ব চালু করেছি"),
        ("Do not disturb is off", "ডু নট ডিস্টার্ব বন্ধ করেছি"),
        ("It's 3:45 PM", "এখন বিকেল ৩টা ৪৫ মিনিট"),
        ("It's 3:00 PM", "এখন বিকেল ৩টা"),
        ("It's 12:00 AM", "এখন রাত ১২টা"),
        ("It's 3:59 AM", "এখন রাত ৩টা ৫৯ মিনিট"),
        ("It's 4:05 AM", "এখন ভোর ৪টা ৫ মিনিট"),
        ("It's 6:00 AM", "এখন সকাল ৬টা"),
        ("It's 11:30 AM", "এখন সকাল ১১টা ৩০ মিনিট"),
        ("It's 12:10 PM", "এখন দুপুর ১২টা ১০ মিনিট"),
        ("It's 2:59 PM", "এখন দুপুর ২টা ৫৯ মিনিট"),
        ("It's 6:15 PM", "এখন সন্ধ্যা ৬টা ১৫ মিনিট"),
        ("It's 8:00 PM", "এখন রাত ৮টা"),
        ("It's Wednesday, 30 December", "আজ বুধবার, ৩০ ডিসেম্বর"),
        ("It's Friday, 1 January", "আজ শুক্রবার, ১ জানুয়ারি"),
        ("The battery is at 80 percent", "ব্যাটারিতে ৮০ শতাংশ চার্জ আছে"),
        ("The battery is at 20 percent. Plug in the charger", "ব্যাটারি ২০ শতাংশে নেমে গেছে। চার্জার লাগান"),
        ("The battery is at 8 percent and charging", "ব্যাটারিতে ৮ শতাংশ চার্জ আছে, এখন চার্জ হচ্ছে"),
        ("Timer set for 10 minutes", "১০ মিনিটের টাইমার চালু করলাম"),
        ("Timer set for 1 hour", "১ ঘণ্টার টাইমার চালু করলাম"),
        ("Timer set for 1 hour 30 minutes", "১ ঘণ্টা ৩০ মিনিটের টাইমার চালু করলাম"),
        ("Timer set for 90 seconds", "৯০ সেকেন্ডের টাইমার চালু করলাম"),
        ("2 hours 1 minute 5 seconds left", "আর ২ ঘণ্টা ১ মিনিট ৫ সেকেন্ড বাকি"),
        ("Your 10 minute timer is done", "আপনার ১০ মিনিটের টাইমার শেষ হয়েছে"),
        ("Your 1 hour 30 minute timer is done", "আপনার ১ ঘণ্টা ৩০ মিনিটের টাইমার শেষ হয়েছে"),
        ("Making Terminal small", "Terminal ছোট করছি"),
        ("Opening Downloads", "Downloads খুলছি"),
        ("I couldn't open Downloads", "Downloads খুলতে পারিনি"),
        ("I couldn't find downloads", "downloads খুঁজে পাইনি"),
        ("Heard: Muted", "শুনেছি: Muted"),
        ("Heard: it's 3:45 PM", "শুনেছি: it's 3:45 PM"),
        ("Heard: 5 minutes left", "শুনেছি: 5 minutes left"),
    ],
)
def test_bangla_for_everyday_commands(english, bangla):
    assert in_language("bn", english) == bangla
    assert in_language("en", english) == english


def test_every_volume_and_player_reply_is_translated():
    def wpctl(argv, **options):
        return subprocess.CompletedProcess(argv, 0, "Volume: 0.50\n", "")

    def broken(argv, **options):
        raise OSError("no wpctl")

    replies = [sound.change(option, run=wpctl).reply for option in ("up", "down", "mute", "unmute")]
    replies += [sound.change("", amount, run=wpctl).reply for amount in range(0, 101)]
    replies.append(sound.change("up", run=broken).reply)

    def players(status, fails=()):
        def call(name, path, interface, method, *args, **options):
            if method == "ListNames":
                return (["org.mpris.MediaPlayer2.one"],)
            if method == "Get":
                return (status,)
            if method in fails:
                raise OSError("stuck")
            return ()

        return call

    for option in media.ACTIONS:
        replies.append(media.control(option, players("Playing")).reply)
    replies.append(media.control("play", players("Stopped")).reply)

    def stuck_on_one_track(name, path, interface, method, *args, **options):
        if method == "Get":
            return (False if args[1][1].startswith("CanGo") else "Playing",)
        return (["org.mpris.MediaPlayer2.one"],)

    replies.append(media.control("next", stuck_on_one_track).reply)
    replies.append(media.control("pause", players("Playing", fails=("Pause",))).reply)
    for reply in replies:
        bangla_only(reply)


def test_every_screen_reply_is_translated():
    class Settings:
        def set_string(self, key, value):
            return True

        set_boolean = set_string

    def screen(level):
        def call(*args, **options):
            return (level,)

        return call

    def broken(*args, **options):
        raise OSError("no desktop")

    replies = [desktop.brightness("up", call=screen(50)).reply, desktop.brightness("up", call=screen(-1)).reply]
    replies += [desktop.brightness("", amount, call=screen(50)).reply for amount in range(0, 101)]
    replies.append(desktop.brightness("down", call=broken).reply)
    for change in (desktop.dark_mode, desktop.do_not_disturb):
        replies += [change(on, settings=lambda *a: Settings()).reply for on in (True, False)]
        replies.append(change(True, settings=lambda *a: None).reply)
    for response in (0, 1, 2, None):
        replies.append(desktop.screenshot(portal=lambda: response, call=broken).reply)
    replies.append(desktop.screenshot(portal=lambda: 2, call=lambda *a, **k: ({"": ["no"]},)).reply)
    replies += [desktop.lock(call=lambda *a, **k: ()).reply, desktop.lock(call=broken).reply]
    for reply in replies:
        bangla_only(reply)


def test_every_time_date_and_battery_reply_is_translated():
    for minute in range(24 * 60):
        bangla_only(facts.time_now(lambda: datetime(2026, 12, 30, minute // 60, minute % 60)).reply)
    for day in range(366):
        bangla_only(facts.date_today(lambda: datetime(2028, 1, 1) + timedelta(days=day)).reply)

    def battery(present=True, level=55.4, state=2):
        return lambda *a, **k: ({"IsPresent": present, "Type": 2, "State": state, "Percentage": level},)

    for call in (battery(), battery(state=1), battery(present=False), lambda *a, **k: ()):
        bangla_only(facts.battery(call).reply)


def test_every_battery_warning_is_translated():
    for level in range(21):
        bangla_only(battery.BatteryWarning(lambda: (level, 2)).due())


def test_every_timer_reply_is_translated(tmp_path):
    now = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    replies = [timers.cancel().reply, timers.left().reply, timers.start(0).reply]
    for seconds in (1, 2, 59, 60, 61, 120, 3600, 3601, 3660, 3661, 7325, 86400):
        replies.append(timers.start(seconds).reply)
        replies.append(timers.left().reply)
        replies.append(timers.cancel().reply)
        timers.start(seconds)
        now[0] += seconds
        replies += timers.due()
    timers.start(5), timers.start(6)
    replies.append(timers.cancel().reply)
    assert len(replies) > 50
    for reply in replies:
        bangla_only(reply)


# what may stand where an f-string of a reply has a placeholder; a new one has to be added here
FILLED = {
    "name": ["Terminal"], "_capital(name)": ["Terminal"], "app.name": ["Terminal"], "folder.name": ["Downloads"],
    "text": ["hello"], "action": ["close", "minimize", "maximize", "restore"],
    "otherwise": ["already minimized", "already maximized", "not minimized or maximized"],
    "where": ["workspace 2", "the next workspace", "the previous workspace"],
    "'on' if on else 'off'": ["on", "off"],
    "level": ["40"], "round(found['Percentage'])": ["62"], "charging": ["", " and charging"],
    "_words(seconds)": ["10 minutes"], "_words(math.ceil(end - now))": ["1 hour 5 minutes"],
    "now.hour % 12 or 12": ["9"], "now.minute": ["05"], "'AM' if now.hour < 12 else 'PM'": ["AM", "PM"],
    "DAYS[today.weekday()]": ["Monday"], "today.day": ["5"], "MONTHS[today.month - 1]": ["January"],
    "when": ["today at 5:00 PM", "on 5 March at 9:00 AM"], "listed": ["today at 5:00 PM: hello"],
    "more": ["", "; and 2 more"], "said.removeprefix('my ')": ["photoshop"],
    "routine.name": ["start work"], "said": ["open Gone App"],
    "free": ["18"], "total": ["250"], "full": ["", ". It is nearly full"],
    "used": ["6.2"], "whole": ["15.5"],
}


def texts(node) -> list[str]:
    """Every string written out that `node` can stand for; none for a value worked out elsewhere."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return texts(node.body) + texts(node.orelse)
    if not isinstance(node, ast.JoinedStr):
        return []
    found = [""]
    for part in node.values:
        fill = [part.value] if isinstance(part, ast.Constant) else FILLED[ast.unparse(part.value)]
        found = [start + end for start in found for end in fill]
    return found


def written_replies(path: Path) -> list[str]:
    """The replies of an `Outcome`, those the window code returns and those the assistant says."""
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        called = getattr(node, "func", None)
        called = getattr(called, "attr", getattr(called, "id", ""))
        if called == "Outcome" and len(node.args) == 2:
            found += texts(node.args[1])
        elif path.name == "windows.py":
            if isinstance(node, ast.Return):
                found += texts(node.value)
            elif isinstance(node, ast.Assign):
                if getattr(node.targets[0], "id", "") in ("problem", "note", "NO_DISPLAY", "ONLY_PRIMARY"):
                    found += texts(node.value)
        elif path.name == "assistant.py":
            if called in ("say", "opened", "notify"):
                found += texts(node.args[0])
            elif called in ("_on_desk", "_carry_out"):
                found += [reply for argument in node.args for reply in texts(argument)]
            elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "NO_EXTENSION":
                found += texts(node.value)
            elif isinstance(node, ast.Tuple) and len(node.elts) == 2:  # in WINDOW_COMMANDS
                found += [reply.replace("{}", "Terminal") for reply in texts(node.elts[1]) if "{}" in reply]
    return found


def test_every_reply_written_out_in_the_code_is_translated():
    """A new reply in any module needs its Bangla: the fixed ones of an `Outcome`, and every
    literal and f-string that windows.py returns or assistant.py says."""
    replies = {path.name: written_replies(path) for path in Path(sarah.__file__).parent.glob("*.py")}
    assert len(replies["windows.py"]) > 20 and len(replies["assistant.py"]) > 15
    assert sum(map(len, replies.values())) > 70
    for reply in (reply for found in replies.values() for reply in found):
        said = in_language("bn", reply)
        assert said != reply and any("\u0980" <= char <= "\u09ff" for char in said), f"no Bangla for: {reply}"


@pytest.mark.parametrize(
    "english,bangla",
    [
        ("I'll remind you today at 5:00 PM: call Rahim", "আজ বিকেল ৫টায় মনে করিয়ে দেব: call Rahim"),
        ("I'll remind you tomorrow at 9:30 AM: this window", "আগামীকাল সকাল ৯টা ৩০ মিনিটে মনে করিয়ে দেব: this window"),
        ("I'll remind you on 5 March 2027 at 12:00 PM: x", "৫ মার্চ, ২০২৭ দুপুর ১২টায় মনে করিয়ে দেব: x"),
        ("Reminder: call Rahim at 5", "রিমাইন্ডার: call Rahim at 5"),
        ("Reminder for yesterday at 11:00 PM: the shop isn't open", "গতকাল রাত ১১টার রিমাইন্ডার: the shop isn't open"),
        ("Cancelled the reminder for 5 March at 8:05 AM: eat", "৫ মার্চ সকাল ৮টা ৫ মিনিটের রিমাইন্ডার বাতিল করেছি: eat"),
        ("Reminder for 31 December 2025 at 9:00 AM: eat", "৩১ ডিসেম্বর, ২০২৫ সকাল ৯টার রিমাইন্ডার: eat"),
        ("Your reminders: on 5 March at 9:00 AM: a", "আপনার রিমাইন্ডারগুলো: ৫ মার্চ সকাল ৯টায়: a"),
        ("Your notes file leads out of your home folder, so I left it alone",
         "আপনার নোটের ফাইলটি হোম ফোল্ডারের বাইরের একটি লিংক, তাই সেটিতে হাত দিইনি"),
        ("A reminder can be at most a year ahead", "সর্বোচ্চ এক বছর পরের রিমাইন্ডার রাখা যায়"),
        ("A reminder can be at most 200 characters", "রিমাইন্ডারে সর্বোচ্চ ২০০ অক্ষর রাখা যায়"),
        ("I can't repeat a reminder yet", "এখনো বারবার মনে করিয়ে দিতে পারি না"),
        ("Your reminders: today at 5:00 PM: a; b: c; tomorrow at 9:00 AM: d; and 2 more",
         "আপনার রিমাইন্ডারগুলো: আজ বিকেল ৫টায়: a; b: c; আগামীকাল সকাল ৯টায়: d; আরও ২টি আছে"),
        ("3 more reminders are on the screen", "আরও ৩টি রিমাইন্ডার স্ক্রিনে আছে"),
        ("Noted: the shop isn't open", "লিখে রাখলাম: the shop isn't open"),
        ("Noted: this window", "লিখে রাখলাম: this window"),
        ("Noted: 2 plus 2 is 4", "লিখে রাখলাম: 2 plus 2 is 4"),
        ("Starting start work", "start work শুরু করছি"),
        ("I skipped “open Gone App”", "“open Gone App” বাদ দিয়েছি"),
        ("I couldn't save the note: Noted: this window", "নোট সেভ করতে পারিনি: Noted: this window"),
        ("I stopped waiting for windows, so some were not moved",
         "উইন্ডোর জন্য আর অপেক্ষা করিনি, তাই কিছু উইন্ডো সরানো হয়নি"),
        ("Opening your notes", "আপনার নোট খুলছি"),
        ("I couldn't open your notes", "আপনার নোট খুলতে পারিনি"),
        ("15 percent of 2400 is 360", "২৪০০-এর ১৫ শতাংশ হলো ৩৬০"),
        ("12 times 8 is 96", "১২ গুণ ৮ হলো ৯৬"),
        ("100 divided by 4 is 25", "১০০-কে ৪ দিয়ে ভাগ করলে হয় ২৫"),
        ("Minus 9 divided by minus 2 is 4.5", "মাইনাস ৯-কে মাইনাস ২ দিয়ে ভাগ করলে হয় ৪.৫"),
        ("Square root of 144 divided by 5 squared is 0.48", "১৪৪-এর বর্গমূলকে ৫-এর বর্গ দিয়ে ভাগ করলে হয় ০.৪৮"),
        ("100 divided by 4 plus 1 is 26", "১০০ ভাগ ৪ যোগ ১ হলো ২৬"),
        ("100 divided by 4 divided by 5 is 5", "১০০ ভাগ ৪ ভাগ ৫ হলো ৫"),
        ("Square root of square root of 16 is 2", "১৬-এর বর্গমূলের বর্গমূল হলো ২"),
        ("Square root of 3 squared is 3", "৩-এর বর্গের বর্গমূল হলো ৩"),
        ("2 cubed squared is 64", "২-এর ঘনের বর্গ হলো ৬৪"),
        ("25 plus 17 minus 3 is 39", "২৫ যোগ ১৭ বিয়োগ ৩ হলো ৩৯"),
        ("Square root of 144 is 12", "১৪৪-এর বর্গমূল হলো ১২"),
        ("5 squared is 25", "৫-এর বর্গ হলো ২৫"),
        ("2 cubed is 8", "২-এর ঘন হলো ৮"),
        ("Minus 5 plus 3 is -2", "মাইনাস ৫ যোগ ৩ হলো মাইনাস ২"),
        ("10 percent of 20 percent of 50 is 1", "৫০-এর ২০ শতাংশের ১০ শতাংশ হলো ১"),
    ],
)
def test_bangla_for_daily_tasks(english, bangla):
    assert in_language("bn", english) == bangla
    assert in_language("en", english) == english


def test_every_sum_reply_is_translated():
    asked = [
        "what is 15 percent of 2400", "12 times 8", "12 into 8", "100 divided by 3", "25 plus 17 minus 3",
        "square root of 144", "square root of 2 plus 1", "5 squared", "3 cubed", "minus 5 plus 2", "5 minus minus 2",
        "negative 4 times 2.5", "the square root of 16 squared", "50 percent of square root of 81",
        "7 % of 1,500", "1 / 0", "square root of minus 4", "999999999 times 999999999", "2 x 3 + 4 ÷ 2 - 1",
    ]
    for said in asked:
        reply = sums.answer(said)
        assert reply, said
        bangla_only(reply)


def test_every_reminder_reply_is_translated(tmp_path):
    now = [datetime(2026, 12, 30, 10, 0)]
    kept = reminders.Reminders(tmp_path / "reminders.json", lambda: now[0])
    text = "দুধ কেনা"
    replies = [kept.upcoming().reply, kept.cancel_all().reply, kept.cancel_last().reply]
    for ahead in (
        timedelta(minutes=5), timedelta(hours=9, minutes=30), timedelta(days=1), timedelta(days=40),
        timedelta(days=360),
    ):
        replies.append(kept.add(reminders.Reminder(now[0] + ahead, text)).reply)
        replies.append(kept.upcoming().reply)
    replies.append(kept.cancel_last().reply)
    replies.append(kept.cancel_all().reply)
    kept.add(reminders.Reminder(now[0] + timedelta(minutes=1), text))
    replies.append(kept.cancel_all().reply)
    for minutes in (1, 3):
        kept.add(reminders.Reminder(now[0] + timedelta(minutes=minutes), text))
    now[0] += timedelta(minutes=4)
    replies += kept.due()
    kept.add(reminders.Reminder(now[0] + timedelta(minutes=1), text))
    now[0] += timedelta(days=3)
    replies += kept.due()
    replies.append("5 more reminders are on the screen")
    assert len(replies) > 15
    for reply in replies:
        bangla_only(reply)


@pytest.mark.parametrize(
    "outcome",
    [
        reminders.NO_TEXT, reminders.NOTHING, reminders.PAST, reminders.FAR, reminders.LONG, reminders.FULL,
        reminders.NONE, reminders.NOT_SAVED, reminders.NOT_CANCELLED, reminders.UNREADABLE, reminders.REPEATS,
        notes.NOT_HEARD, notes.NOT_SAVED, notes.LEADS_OUT, notes.NONE, notes.NOT_OPENED,
    ],
)
def test_the_fixed_replies_of_notes_and_reminders(outcome):
    bangla_only(outcome.reply)


@pytest.mark.parametrize("reply", [reminders.DAMAGED, "Go ahead", "OK, no note"])
def test_other_fixed_replies_of_daily_tasks(reply):
    bangla_only(reply)


def test_the_times_left_in_english_are_the_commands_to_say():
    said = in_language("bn", reminders.NO_TIME.reply)
    assert "কখন" in said and "“at 5 PM”" in said and "“in 20 minutes”" in said


DISK = "18 gigabytes of 250 are free on the disk"
MEMORY = "6.2 gigabytes of 15.5 of memory are used, 9.3 are free"
BANGLA_DISK = "ডিস্কে ২৫০ গিগাবাইটের মধ্যে ১৮ গিগাবাইট খালি আছে"
BANGLA_MEMORY = "মেমোরি ১৫.৫ গিগাবাইটের মধ্যে ৬.২ ব্যবহার হচ্ছে, ৯.৩ খালি আছে"


@pytest.mark.parametrize(
    "english,bangla",
    [
        (DISK, BANGLA_DISK),
        (f"{DISK}. It is nearly full", f"{BANGLA_DISK}। ডিস্ক প্রায় ভরে গেছে"),
        ("7.2 gigabytes of 64 are free on the disk", "ডিস্কে ৬৪ গিগাবাইটের মধ্যে ৭.২ গিগাবাইট খালি আছে"),
        (MEMORY, BANGLA_MEMORY),
        ("I couldn't read the disk", "ডিস্কের খবর জানতে পারিনি"),
        ("I couldn't read the memory", "মেমোরির খবর জানতে পারিনি"),
        # the whole computer status, said as one
        (f"{DISK}. {MEMORY}", f"{BANGLA_DISK}। {BANGLA_MEMORY}"),
        (
            f"{DISK}. It is nearly full. {MEMORY}. The battery is at 80 percent and charging",
            f"{BANGLA_DISK}। ডিস্ক প্রায় ভরে গেছে। {BANGLA_MEMORY}। ব্যাটারিতে ৮০ শতাংশ চার্জ আছে, এখন চার্জ হচ্ছে",
        ),
        (
            f"{DISK}. {MEMORY}. The battery is at 8 percent",
            f"{BANGLA_DISK}। {BANGLA_MEMORY}। ব্যাটারিতে ৮ শতাংশ চার্জ আছে",
        ),
        (
            f"I couldn't read the disk. {MEMORY}. I couldn't read the battery",
            f"ডিস্কের খবর জানতে পারিনি। {BANGLA_MEMORY}। ব্যাটারির খবর জানতে পারিনি",
        ),
        (
            f"{DISK}. I couldn't read the memory",
            f"{BANGLA_DISK}। মেমোরির খবর জানতে পারিনি",
        ),
        # what was heard is repeated whole, and a status is not made out of other replies
        (f"Heard: {DISK}. {MEMORY}", f"শুনেছি: {DISK}. {MEMORY}"),
    ],
)
def test_bangla_for_the_computer_status(english, bangla):
    assert in_language("bn", english) == bangla
    assert in_language("en", english) == english


def test_only_what_sarah_does_by_herself_has_no_reply_for_being_off():
    assert [task.key for task in TASKS if not task.off_reply] == ["battery_warning", "guess"]


def test_guessing_is_a_task_of_its_own_and_is_on_by_default():
    assert TASKS[-1].key == "guess" and TASKS[-1].label == "Guess misheard commands"
    assert in_language("bn", "Did you mean: maximize Terminal?") == "আপনি কি বলতে চেয়েছেন: maximize Terminal?"
    assert in_language("bn", "Yes") == "হ্যাঁ" and in_language("bn", "Teach") == "শেখান"


@pytest.mark.parametrize(
    "english, bangla",
    [
        ("Wi-Fi is on", "ওয়াই-ফাই চালু করেছি"),
        ("Wi-Fi is off", "ওয়াই-ফাই বন্ধ করেছি"),
        ("Bluetooth is on", "ব্লুটুথ চালু করেছি"),
        ("Bluetooth is off", "ব্লুটুথ বন্ধ করেছি"),
        ("This computer has no Wi-Fi", "এই কম্পিউটারে ওয়াই-ফাই নেই"),
        ("This computer has no Bluetooth", "এই কম্পিউটারে ব্লুটুথ নেই"),
        (
            "Wi-Fi is switched off by a key or switch on the computer",
            "কম্পিউটারের কোনো বোতাম বা সুইচ দিয়ে ওয়াই-ফাই বন্ধ করা আছে",
        ),
        (
            "Bluetooth is switched off by a key or switch on the computer",
            "কম্পিউটারের কোনো বোতাম বা সুইচ দিয়ে ব্লুটুথ বন্ধ করা আছে",
        ),
        ("I couldn't change Wi-Fi", "ওয়াই-ফাই চালু বা বন্ধ করতে পারিনি"),
        ("I couldn't change Bluetooth", "ব্লুটুথ চালু বা বন্ধ করতে পারিনি"),
        ("Wi-Fi and Bluetooth is turned off", "ওয়াই-ফাই আর ব্লুটুথের সুবিধা বন্ধ করা আছে"),
    ],
)
def test_wifi_and_bluetooth_replies_are_exact(english, bangla):
    assert in_language("bn", english) == bangla
