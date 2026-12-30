import pytest

from sarah.assistant import NO_EXTENSION
from sarah.replies import in_language
from sarah.tasks import TASKS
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


@pytest.mark.parametrize("fixed", [NO_EXTENSION, NO_DISPLAY, ONLY_PRIMARY, *(task.off_reply for task in TASKS)])
def test_every_fixed_reply_is_translated(fixed):
    said = in_language("bn", fixed)
    assert said != fixed and any("\u0980" <= char <= "\u09ff" for char in said)


def test_an_unknown_message_stays_as_it_is():
    assert in_language("bn", "Something new") == "Something new"
