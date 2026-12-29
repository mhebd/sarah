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
