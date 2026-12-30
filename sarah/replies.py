"""What SARAH says, in Bangla. Replies are written in English everywhere else."""

import re

_THIS_WINDOW = "এই উইন্ডো"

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
    "Opening apps is turned off": "অ্যাপ খোলার সুবিধা বন্ধ করা আছে",
    "Moving windows is turned off": "উইন্ডো সরানোর সুবিধা বন্ধ করা আছে",
    "Closing apps is turned off": "অ্যাপ বন্ধ করার সুবিধা বন্ধ করা আছে",
    "Minimizing and maximizing is turned off": "মিনিমাইজ ও ম্যাক্সিমাইজ করার সুবিধা বন্ধ করা আছে",
}
_BANGLA_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
TEST_SENTENCES = {"en": "Hello, this is how I will sound.", "bn": "হ্যালো, আমার কণ্ঠ এমন শোনাবে।"}


def in_language(language: str, message: str) -> str:
    """`message` in that language, or as it is if there is no translation."""
    if language != "bn":
        return message
    if message in _FIXED:
        return _FIXED[message]
    for english, bangla in _BANGLA:
        if match := re.fullmatch(english, message, re.DOTALL):
            name = match[1] if match.re.groups else ""
            if english.endswith(r"(\d+)"):  # a number SARAH says, not part of an app's name
                name = name.translate(_BANGLA_DIGITS)
            return bangla.replace("{}", _THIS_WINDOW if name.lower() == "this window" else name, 1)
    return message
