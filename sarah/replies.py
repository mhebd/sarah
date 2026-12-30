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


def _digits(text: str) -> str:
    return text.translate(_BANGLA_DIGITS)


def _duration(said: str, of: bool = False) -> str:
    """"1 hour 30 minutes" in Bangla; with `of`, as said before "timer"."""
    bangla = " ".join(f"{_digits(n)} {_UNITS[unit]}" for n, unit in re.findall(r"(\d+) (hour|minute|second)", said))
    if not of:
        return bangla
    return bangla + ("র" if bangla.endswith("ঘণ্টা") else "ের")


def _time(match: re.Match) -> str:
    hour, minute, half = int(match[1]), int(match[2]), match[3]
    of_day = hour % 12 + (12 if half == "PM" else 0)
    part = next(name for start, name in _PARTS_OF_DAY if of_day >= start)
    minutes = f" {_digits(str(minute))} মিনিট" if minute else ""
    return f"এখন {part} {_digits(str(hour))}টা{minutes}"


def _date(match: re.Match) -> str:
    return f"আজ {_DAYS[match[1]]}, {_digits(match[2])} {_MONTHS[match[3]]}"


# replies with numbers, days and the like: the whole English reply, and what makes the Bangla
_WORKED_OUT = [
    (r"Volume (\d+) percent", lambda m: f"ভলিউম {_digits(m[1])} শতাংশ"),
    (r"Brightness (\d+) percent", lambda m: f"ব্রাইটনেস {_digits(m[1])} শতাংশ"),
    (r"Dark mode is (on|off)", lambda m: f"ডার্ক মোড {'চালু' if m[1] == 'on' else 'বন্ধ'} করেছি"),
    (r"Do not disturb is (on|off)", lambda m: f"ডু নট ডিস্টার্ব {'চালু' if m[1] == 'on' else 'বন্ধ'} করেছি"),
    (r"It's (\d{1,2}):(\d\d) (AM|PM)", _time),
    (rf"It's ({'|'.join(_DAYS)}), (\d{{1,2}}) ({'|'.join(_MONTHS)})", _date),
    (r"The battery is at (\d+) percent( and charging)?",
     lambda m: f"ব্যাটারিতে {_digits(m[1])} শতাংশ চার্জ আছে" + (", এখন চার্জ হচ্ছে" if m[2] else "")),
    (rf"Timer set for {_DURATION}", lambda m: f"{_duration(m[1], of=True)} টাইমার চালু করলাম"),
    (rf"{_DURATION} left", lambda m: f"আর {_duration(m[1])} বাকি"),
    (rf"Your {_DURATION} timer is done", lambda m: f"আপনার {_duration(m[1], of=True)} টাইমার শেষ হয়েছে"),
]

# English, with (.+) for a name, and the Bangla with {} in its place; the first that fits is used
_BANGLA = [
    # first: what was heard is repeated whole, however much it looks like one of the others
    (r"Heard: (.*)", "শুনেছি: {}"),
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
    "Opening apps is turned off": "অ্যাপ খোলার সুবিধা বন্ধ করা আছে",
    "Moving windows is turned off": "উইন্ডো সরানোর সুবিধা বন্ধ করা আছে",
    "Closing apps is turned off": "অ্যাপ বন্ধ করার সুবিধা বন্ধ করা আছে",
    "Minimizing and maximizing is turned off": "মিনিমাইজ ও ম্যাক্সিমাইজ করার সুবিধা বন্ধ করা আছে",
    "Volume and media is turned off": "ভলিউম আর গান-ভিডিও নিয়ন্ত্রণের সুবিধা বন্ধ করা আছে",
    "Screen and notifications is turned off": "স্ক্রিন আর নোটিফিকেশনের সুবিধা বন্ধ করা আছে",
    "Time, battery and timers is turned off": "সময়, ব্যাটারি আর টাইমারের সুবিধা বন্ধ করা আছে",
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
}
TEST_SENTENCES = {"en": "Hello, this is how I will sound.", "bn": "হ্যালো, আমার কণ্ঠ এমন শোনাবে।"}


def in_language(language: str, message: str) -> str:
    """`message` in that language, or as it is if there is no translation."""
    if language != "bn":
        return message
    if message in _FIXED:
        return _FIXED[message]
    for english, say in _WORKED_OUT:
        if match := re.fullmatch(english, message):
            return say(match)
    for english, bangla in _BANGLA:
        if match := re.fullmatch(english, message, re.DOTALL):
            name = match[1] if match.re.groups else ""
            if english.endswith(r"(\d+)"):  # a number SARAH says, not part of an app's name
                name = _digits(name)
            return bangla.replace("{}", _THIS_WINDOW if name.lower() == "this window" else name, 1)
    return message
