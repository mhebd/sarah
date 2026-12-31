"""What SARAH says, in Bangla. Replies are written in English everywhere else."""

import re

_THIS_WINDOW = "এই উইন্ডো"
_BANGLA_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_DAYS = {
    "Monday": "সোমবার", "Tuesday": "মঙ্গলবার", "Wednesday": "বুধবার", "Thursday": "বৃহস্পতিবার",
    "Friday": "শুক্রবার", "Saturday": "শনিবার", "Sunday": "রবিবার",
}
_MONTHS = {
    "January": "জানুয়ারি", "February": "ফেব্রুয়ারি", "March": "মার্চ", "April": "এপ্রিল", "May": "মে", "June": "জুন",
    "July": "জুলাই", "August": "আগস্ট", "September": "সেপ্টেম্বর", "October": "অক্টোবর", "November": "নভেম্বর",
    "December": "ডিসেম্বর",
}
# from which hour of the day each part of it starts
_PARTS_OF_DAY = ((20, "রাত"), (18, "সন্ধ্যা"), (15, "বিকেল"), (12, "দুপুর"), (6, "সকাল"), (4, "ভোর"), (0, "রাত"))
_UNITS = {"hour": "ঘণ্টা", "minute": "মিনিট", "second": "সেকেন্ড"}
# one or more of "1 hour", "30 minutes"
_DURATION = r"((?:\d+ (?:hour|minute|second)s?(?: (?=\d))?)+)"


# when a reminder is for, as sarah/reminders.py says it
_WHEN = (
    rf"(?:today|tomorrow|yesterday|(?:on )?\d{{1,2}} (?:{'|'.join(_MONTHS)})(?: \d{{4}})?) at \d{{1,2}}:\d\d (?:AM|PM)"
)
_RELATIVE = {"today": "আজ", "tomorrow": "আগামীকাল", "yesterday": "গতকাল"}
_SIGNS = {"plus": "যোগ", "minus": "বিয়োগ", "times": "গুণ", "divided by": "ভাগ"}
_POWERS = {"squared": "বর্গ", "cubed": "ঘন"}
# what a sum is read back with; see sarah/sums.py
_SUM_WORD = rf"\d+(?:\.\d+)?|percent of|[Ss]quare root of|[Mm]inus|{'|'.join([*_SIGNS, *_POWERS])}"


def _digits(text: str) -> str:
    return text.translate(_BANGLA_DIGITS)


def _duration(said: str, of: bool = False) -> str:
    """"1 hour 30 minutes" in Bangla; with `of`, as said before "timer"."""
    bangla = " ".join(f"{_digits(n)} {_UNITS[unit]}" for n, unit in re.findall(r"(\d+) (hour|minute|second)", said))
    if not of:
        return bangla
    return bangla + ("র" if bangla.endswith("ঘণ্টা") else "ের")


def _clock(hour: str, minute: str, half: str) -> str:
    """"সন্ধ্যা ৬টা ১৫ মিনিট"."""
    of_day = int(hour) % 12 + (12 if half == "PM" else 0)
    part = next(name for start, name in _PARTS_OF_DAY if of_day >= start)
    minutes = f" {_digits(str(int(minute)))} মিনিট" if int(minute) else ""
    return f"{part} {_digits(str(int(hour)))}টা{minutes}"


def _time(match: re.Match) -> str:
    return f"এখন {_clock(match[1], match[2], match[3])}"


def _when(said: str, of: bool = False) -> str:
    """"today at 5:00 PM" in Bangla, as said for a time: "আজ বিকেল ৫টায়"; with `of`, "৫টার"."""
    day, clock = said.split(" at ")
    if day in _RELATIVE:
        day = _RELATIVE[day]
    else:
        number, month, *year = day.removeprefix("on ").split()
        day = f"{_digits(number)} {_MONTHS[month]}" + (f", {_digits(year[0])}" if year else "")
    hour, rest = clock.split(":")
    at = _clock(hour, *rest.split())
    if at.endswith("মিনিট"):
        return f"{day} {at}{'ের' if of else 'ে'}"
    return f"{day} {at}{'র' if of else 'য়'}"


def _with(said: str, after_digit: str, after_word: str) -> str:
    """With a case ending: "৫-এর" after a number, "বর্গের" after a word."""
    return said + (f"-{after_digit}" if said[-1].isdigit() else after_word)


def _listed(body: str) -> str:
    """The reminders of "Your reminders: ...": their own words may hold "; " and ": "."""
    more = re.fullmatch(r"(.*); and (\d+) more", body, re.DOTALL)
    if more:
        body = more[1]
    entries = []
    for entry in re.split(rf"; (?={_WHEN}: )", body):
        when, _, text = entry.partition(": ")
        entries.append(f"{_when(when)}: {text}")
    if more:
        entries.append(f"আরও {_digits(more[2])}টি আছে")
    return "আপনার রিমাইন্ডারগুলো: " + "; ".join(entries)


def _sum(message: str) -> str | None:
    """"15 percent of 2400 is 360" in Bangla, or None if `message` is no sum."""
    if not (match := re.fullmatch(r"(.+) is (-?)(\d+(?:\.\d+)?)", message)):
        return None
    words = [word.lower() for word in re.findall(_SUM_WORD, match[1])]
    if " ".join(words) != match[1].lower():
        return None

    def factor(i: int) -> tuple[str, int]:
        word = words[i]
        if word in ("minus", "square root of"):
            said, i = factor(i + 1)
            return (f"মাইনাস {said}" if word == "minus" else f"{_with(said, 'এর', 'ের')} বর্গমূল"), i
        said, i = _digits(word), i + 1
        if words[i : i + 1] == ["percent of"]:  # it takes in what follows it
            of, i = factor(i + 1)
            return f"{_with(of, 'এর', 'ের')} {said} শতাংশ", i
        while i < len(words) and words[i] in _POWERS:
            said, i = f"{_with(said, 'এর', 'ের')} {_POWERS[words[i]]}", i + 1
        return said, i

    result = f"{'মাইনাস ' if match[2] else ''}{_digits(match[3])}"
    try:
        said, i = factor(0)
        # one division by itself has a sentence of its own
        if words[i : i + 1] == ["divided by"]:
            by, end = factor(i + 1)
            if end == len(words):
                return f"{_with(said, 'কে', 'কে')} {by} দিয়ে ভাগ করলে হয় {result}"
        while i < len(words):
            sign = _SIGNS[words[i]]
            following, i = factor(i + 1)
            said = f"{said} {sign} {following}"
    except (IndexError, KeyError):
        return None
    return f"{said} হলো {result}"


# the parts of the computer's status, each a sentence; said alone or together
_STATUS = [
    (r"([\d.]+) gigabytes of ([\d.]+) are free on the disk",
     lambda m: f"ডিস্কে {_digits(m[2])} গিগাবাইটের মধ্যে {_digits(m[1])} গিগাবাইট খালি আছে"),
    (r"It is nearly full", lambda m: "ডিস্ক প্রায় ভরে গেছে"),
    (r"([\d.]+) gigabytes of ([\d.]+) of memory are used, ([\d.]+) are free",
     lambda m: f"মেমোরি {_digits(m[2])} গিগাবাইটের মধ্যে {_digits(m[1])} ব্যবহার হচ্ছে, {_digits(m[3])} খালি আছে"),
    (r"I couldn't read the disk", lambda m: "ডিস্কের খবর জানতে পারিনি"),
    (r"I couldn't read the memory", lambda m: "মেমোরির খবর জানতে পারিনি"),
]


def _status(message: str) -> str | None:
    """The computer's status in Bangla, or None if `message` holds anything else."""
    said = []
    for part in message.split(". "):
        for english, say in [*_STATUS, _BATTERY, (r"I couldn't read the battery", lambda m: _FIXED[m[0]])]:
            if match := re.fullmatch(english, part):
                said.append(say(match))
                break
        else:
            return None
    return "। ".join(said)


def _date(match: re.Match) -> str:
    return f"আজ {_DAYS[match[1]]}, {_digits(match[2])} {_MONTHS[match[3]]}"


_BATTERY = (
    r"The battery is at (\d+) percent( and charging)?",
    lambda m: f"ব্যাটারিতে {_digits(m[1])} শতাংশ চার্জ আছে" + (", এখন চার্জ হচ্ছে" if m[2] else ""),
)

# replies with numbers, days and the like: the whole English reply, and what makes the Bangla
_WORKED_OUT = [
    (r"Volume (\d+) percent", lambda m: f"ভলিউম {_digits(m[1])} শতাংশ"),
    (r"Brightness (\d+) percent", lambda m: f"ব্রাইটনেস {_digits(m[1])} শতাংশ"),
    (r"Dark mode is (on|off)", lambda m: f"ডার্ক মোড {'চালু' if m[1] == 'on' else 'বন্ধ'} করেছি"),
    (r"Do not disturb is (on|off)", lambda m: f"ডু নট ডিস্টার্ব {'চালু' if m[1] == 'on' else 'বন্ধ'} করেছি"),
    (r"It's (\d{1,2}):(\d\d) (AM|PM)", _time),
    (rf"It's ({'|'.join(_DAYS)}), (\d{{1,2}}) ({'|'.join(_MONTHS)})", _date),
    _BATTERY,
    (r"The battery is at (\d+) percent\. Plug in the charger",
     lambda m: f"ব্যাটারি {_digits(m[1])} শতাংশে নেমে গেছে। চার্জার লাগান"),
    (rf"Timer set for {_DURATION}", lambda m: f"{_duration(m[1], of=True)} টাইমার চালু করলাম"),
    (rf"{_DURATION} left", lambda m: f"আর {_duration(m[1])} বাকি"),
    (rf"Your {_DURATION} timer is done", lambda m: f"আপনার {_duration(m[1], of=True)} টাইমার শেষ হয়েছে"),
]

# replies that repeat the user's own words, which are kept as they are whatever they look like
_REPEATED = [
    (r"Noted: (.*)", lambda m: f"লিখে রাখলাম: {m[1]}"),
    (rf"I'll remind you ({_WHEN}): (.*)", lambda m: f"{_when(m[1])} মনে করিয়ে দেব: {m[2]}"),
    (r"I couldn't save the note: (.*)", lambda m: f"নোট সেভ করতে পারিনি: {m[1]}"),
    (r"Reminder: (.*)", lambda m: f"রিমাইন্ডার: {m[1]}"),
    (rf"Reminder for ({_WHEN}): (.*)", lambda m: f"{_when(m[1], of=True)} রিমাইন্ডার: {m[2]}"),
    (rf"Your reminders: ({_WHEN}: .*)", lambda m: _listed(m[1])),
    (rf"Cancelled the reminder for ({_WHEN}): (.*)",
     lambda m: f"{_when(m[1], of=True)} রিমাইন্ডার বাতিল করেছি: {m[2]}"),
    (r"Starting (.*)", lambda m: f"{m[1]} শুরু করছি"),
    (r"I skipped “(.*)”", lambda m: f"“{m[1]}” বাদ দিয়েছি"),
    (r"(\d+) more reminders are on the screen", lambda m: f"আরও {_digits(m[1])}টি রিমাইন্ডার স্ক্রিনে আছে"),
]

# English, with (.+) for a name, and the Bangla with {} in its place; the first that fits is used
_BANGLA = [
    # first: what was heard is repeated whole, however much it looks like one of the others
    (r"Heard: (.*)", "শুনেছি: {}"),
    (r"Did you mean: (.+)\?", "আপনি কি বলতে চেয়েছেন: {}?"),
    (r"Ignored, no 'Sarah' heard: (.*)", "বাদ দিয়েছি, 'Sarah' শুনিনি: {}"),
    (r"Opening (.+)", "{} খুলছি"),
    (r"Moving (.+)", "{} সরাচ্ছি"),
    (r"Closing (.+)", "{} বন্ধ করছি"),
    (r"Minimizing (.+)", "{} মিনিমাইজ করছি"),
    (r"Maximizing (.+)", "{} ম্যাক্সিমাইজ করছি"),
    (r"Restoring (.+)", "{} ফিরিয়ে আনছি"),
    (r"Making (.+) small", "{} ছোট করছি"),
    (r"Switching to (.+)", "{} অ্যাপে যাচ্ছি"),
    (r"Showing the desktop", "ডেস্কটপ দেখাচ্ছি"),
    (r"Going to workspace (\d+)", "{} নম্বর ওয়ার্কস্পেসে যাচ্ছি"),
    (r"Going to the next workspace", "পরের ওয়ার্কস্পেসে যাচ্ছি"),
    (r"Going to the previous workspace", "আগের ওয়ার্কস্পেসে যাচ্ছি"),
    (r"I couldn't find the window of (.+)", "{} অ্যাপের উইন্ডো খুঁজে পাইনি"),
    (r"I couldn't find (.+)", "{} খুঁজে পাইনি"),
    (r"I couldn't open (.+)", "{} খুলতে পারিনি"),
    (r"I couldn't move (.+)", "{} সরাতে পারিনি"),
    (r"I couldn't close (.+)", "{} বন্ধ করতে পারিনি"),
    (r"I couldn't minimize (.+)", "{} মিনিমাইজ করতে পারিনি"),
    (r"I couldn't maximize (.+)", "{} ম্যাক্সিমাইজ করতে পারিনি"),
    (r"I couldn't restore (.+)", "{} ফিরিয়ে আনতে পারিনি"),
    (r"I couldn't make (.+) small", "{} ছোট করতে পারিনি"),
    (r"I couldn't switch to (.+)", "{} অ্যাপে যেতে পারিনি"),
    (r"I couldn't switch workspaces", "ওয়ার্কস্পেস বদলাতে পারিনি"),
    (r"(.+) isn't open", "{} খোলা নেই"),
    (r"(.+) is already minimized", "{} আগে থেকেই মিনিমাইজ করা"),
    (r"(.+) is minimized", "{} মিনিমাইজ করা আছে"),
    (r"(.+) is already small", "{} আগে থেকেই ছোট"),
    (r"(.+) is already maximized", "{} আগে থেকেই ম্যাক্সিমাইজ করা"),
    (r"(.+) is not minimized or maximized", "{} মিনিমাইজ বা ম্যাক্সিমাইজ করা নেই"),
    (r"(.+) is still open\. It may be asking you something", "{} এখনো খোলা। অ্যাপটি হয়তো আপনার কাছে কিছু জানতে চাইছে"),
    (r"There is no window to move", "সরানোর মতো কোনো উইন্ডো নেই"),
    (r"There is no window to make small", "ছোট করার মতো কোনো উইন্ডো নেই"),
    (r"There is no other workspace there", "ওদিকে আর কোনো ওয়ার্কস্পেস নেই"),
    (r"There is no window to close", "বন্ধ করার মতো কোনো উইন্ডো নেই"),
    (r"I stopped waiting for windows, so some were not moved", "উইন্ডোর জন্য আর অপেক্ষা করিনি, তাই কিছু উইন্ডো সরানো হয়নি"),
    (r"There is no window to minimize", "মিনিমাইজ করার মতো কোনো উইন্ডো নেই"),
    (r"There is no window to maximize", "ম্যাক্সিমাইজ করার মতো কোনো উইন্ডো নেই"),
    (r"There is no window to restore", "ফিরিয়ে আনার মতো কোনো উইন্ডো নেই"),
    (r"There is no second display", "দ্বিতীয় কোনো ডিসপ্লে নেই"),
    (r"Only your primary display has workspaces", "শুধু আপনার প্রধান ডিসপ্লেতে ওয়ার্কস্পেস আছে"),
    (r"I can't control windows right now\..*",
     "এখন উইন্ডো নিয়ন্ত্রণ করতে পারছি না। স্ক্রিন লক করা না থাকলে SARAH-র install-service আবার চালান, তারপর লগ আউট করে লগ ইন করুন"),
]
_FIXED = {  # these look like one of the above with a name
    "Teach": "শেখান",  # the button on a "Heard: ..." popup
    "Yes": "হ্যাঁ",  # the button on a "Did you mean: ..." popup
    "Opening apps is turned off": "অ্যাপ খোলার সুবিধা বন্ধ করা আছে",
    "Moving windows is turned off": "উইন্ডো সরানোর সুবিধা বন্ধ করা আছে",
    "Closing apps is turned off": "অ্যাপ বন্ধ করার সুবিধা বন্ধ করা আছে",
    "Minimizing and maximizing is turned off": "মিনিমাইজ ও ম্যাক্সিমাইজ করার সুবিধা বন্ধ করা আছে",
    "Volume and media is turned off": "ভলিউম আর গান-ভিডিও নিয়ন্ত্রণের সুবিধা বন্ধ করা আছে",
    "Screen and notifications is turned off": "স্ক্রিন আর নোটিফিকেশনের সুবিধা বন্ধ করা আছে",
    "Wi-Fi is on": "ওয়াই-ফাই চালু করেছি",
    "Wi-Fi is off": "ওয়াই-ফাই বন্ধ করেছি",
    "Bluetooth is on": "ব্লুটুথ চালু করেছি",
    "Bluetooth is off": "ব্লুটুথ বন্ধ করেছি",
    "This computer has no Wi-Fi": "এই কম্পিউটারে ওয়াই-ফাই নেই",
    "This computer has no Bluetooth": "এই কম্পিউটারে ব্লুটুথ নেই",
    "Wi-Fi is switched off by a key or switch on the computer": "কম্পিউটারের কোনো বোতাম বা সুইচ দিয়ে ওয়াই-ফাই বন্ধ করা আছে",
    "Bluetooth is switched off by a key or switch on the computer": "কম্পিউটারের কোনো বোতাম বা সুইচ দিয়ে ব্লুটুথ বন্ধ করা আছে",
    "I couldn't change Wi-Fi": "ওয়াই-ফাই চালু বা বন্ধ করতে পারিনি",
    "I couldn't change Bluetooth": "ব্লুটুথ চালু বা বন্ধ করতে পারিনি",
    "Wi-Fi and Bluetooth is turned off": "ওয়াই-ফাই আর ব্লুটুথের সুবিধা বন্ধ করা আছে",
    "Time, battery, timers, sums and computer status is turned off":
        "সময়, ব্যাটারি, টাইমার, হিসাব আর কম্পিউটারের অবস্থা জানানোর সুবিধা বন্ধ করা আছে",
    "Muted": "সাউন্ড মিউট করেছি",
    "Unmuted": "সাউন্ড আবার চালু করেছি",
    "I couldn't change the volume": "ভলিউম বদলাতে পারিনি",
    "Playing": "চালাচ্ছি",
    "Paused": "থামিয়ে দিলাম",
    "Next track": "পরেরটা চালাচ্ছি",
    "Previous track": "আগেরটা চালাচ্ছি",
    "Nothing is playing": "এখন কিছু চলছে না",
    "This player can't skip": "এই প্লেয়ারে পরেরটা বা আগেরটায় যাওয়া যাচ্ছে না",
    "I couldn't control the player": "প্লেয়ার নিয়ন্ত্রণ করতে পারিনি",
    "I can't change the brightness of this screen": "এই স্ক্রিনের ব্রাইটনেস বদলাতে পারি না",
    "I couldn't change the brightness": "ব্রাইটনেস বদলাতে পারিনি",
    "I couldn't change dark mode": "ডার্ক মোড বদলাতে পারিনি",
    "I couldn't change do not disturb": "ডু নট ডিস্টার্ব বদলাতে পারিনি",
    "Screenshot saved": "স্ক্রিনশট সেভ করেছি",
    "The screenshot was not allowed": "স্ক্রিনশট নেওয়ার অনুমতি দেওয়া হয়নি",
    "I couldn't take a screenshot": "স্ক্রিনশট নিতে পারিনি",
    "Locking the screen": "স্ক্রিন লক করছি",
    "I couldn't lock the screen": "স্ক্রিন লক করতে পারিনি",
    "There is no timer": "কোনো টাইমার চালু নেই",
    "A timer can be from 1 second to 24 hours": "টাইমার ১ সেকেন্ড থেকে ২৪ ঘণ্টা পর্যন্ত হতে পারে",
    "The timer is cancelled": "টাইমার বাতিল করেছি",
    "All timers are cancelled": "সব টাইমার বাতিল করেছি",
    "This computer has no battery": "এই কম্পিউটারে কোনো ব্যাটারি নেই",
    "I couldn't read the battery": "ব্যাটারির খবর জানতে পারিনি",
    "Notes and reminders is turned off": "নোট আর রিমাইন্ডারের সুবিধা বন্ধ করা আছে",
    "Go ahead": "বলুন",
    "OK, no note": "ঠিক আছে, নোট রাখছি না",
    "I didn't hear a note": "কোনো নোট শুনতে পাইনি",
    "I couldn't save the note": "নোট সেভ করতে পারিনি",
    "Your notes file leads out of your home folder, so I left it alone":
        "আপনার নোটের ফাইলটি হোম ফোল্ডারের বাইরের একটি লিংক, তাই সেটিতে হাত দিইনি",
    "There are no notes yet": "এখনো কোনো নোট নেই",
    "Opening your notes": "আপনার নোট খুলছি",
    "I couldn't open your notes": "আপনার নোট খুলতে পারিনি",
    # the commands are spoken in English, so the examples stay English
    "When should I remind you? Say at 5 PM, or in 20 minutes":
        "কখন মনে করিয়ে দেব? বলুন “at 5 PM” বা “in 20 minutes”",
    "What should I remind you about?": "কী মনে করিয়ে দেব?",
    "What should I remind you about, and when?": "কী মনে করিয়ে দেব, আর কখন?",
    "That time has already passed": "সেই সময়টা পার হয়ে গেছে",
    "A reminder can be at most a year ahead": "সর্বোচ্চ এক বছর পরের রিমাইন্ডার রাখা যায়",
    "A reminder can be at most 200 characters": "রিমাইন্ডারে সর্বোচ্চ ২০০ অক্ষর রাখা যায়",
    "There are already 100 reminders": "এর মধ্যেই ১০০টি রিমাইন্ডার আছে",
    "There are no reminders": "কোনো রিমাইন্ডার নেই",
    "I couldn't save the reminder": "রিমাইন্ডার সেভ করতে পারিনি",
    "I couldn't cancel the reminder": "রিমাইন্ডার বাতিল করতে পারিনি",
    "I couldn't read your reminders": "আপনার রিমাইন্ডারগুলো পড়তে পারিনি",
    "I can't repeat a reminder yet": "এখনো বারবার মনে করিয়ে দিতে পারি না",
    "Your reminders file was damaged, so I set it aside":
        "আপনার রিমাইন্ডারের ফাইলটি নষ্ট হয়ে গিয়েছিল, তাই সরিয়ে রেখেছি",
    "The reminder is cancelled": "রিমাইন্ডার বাতিল করেছি",
    "All reminders are cancelled": "সব রিমাইন্ডার বাতিল করেছি",
    "You can't divide by zero": "শূন্য দিয়ে ভাগ করা যায় না",
    "You can't take the square root of a negative number": "ঋণাত্মক সংখ্যার বর্গমূল করা যায় না",
    "That number is too big": "সংখ্যাটা অনেক বড়",
}
TEST_SENTENCES = {"en": "Hello, this is how I will sound.", "bn": "হ্যালো, আমার কণ্ঠ এমন শোনাবে।"}


def in_language(language: str, message: str) -> str:
    """`message` in that language, or as it is if there is no translation."""
    if language != "bn":
        return message
    if message in _FIXED:
        return _FIXED[message]
    for english, say in _REPEATED:
        if match := re.fullmatch(english, message, re.DOTALL):
            return say(match)
    for english, say in _WORKED_OUT:
        if match := re.fullmatch(english, message):
            return say(match)
    if said := _sum(message) or _status(message):
        return said
    for english, bangla in _BANGLA:
        if match := re.fullmatch(english, message, re.DOTALL):
            name = match[1] if match.re.groups else ""
            if english.endswith(r"(\d+)"):  # a number SARAH says, not part of an app's name
                name = _digits(name)
            return bangla.replace("{}", _THIS_WINDOW if name.lower() == "this window" else name, 1)
    return message
