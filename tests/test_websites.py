import pytest

from conftest import RealDesktop
from sarah.intent import Refused
from sarah.websites import (
    asks_for_website, clean_url, find_website, open_website, same_website, website_name,
)


@pytest.mark.parametrize(
    "typed, saved",
    [
        ("youtube.com", "https://youtube.com"),
        ("  www.youtube.com/feed?a=1&b=%20#top \n", "https://www.youtube.com/feed?a=1&b=%20#top"),
        ("HTTP://Example.com/Path", "http://Example.com/Path"),
        ("https://example.com", "https://example.com"),
        ("example.com:8080/x", "https://example.com:8080/x"),
        ("localhost:3000", "https://localhost:3000"),
        ("http://localhost", "http://localhost"),
        ("http://router/admin", "http://router/admin"),
        ("192.168.0.1", "https://192.168.0.1"),
        ("http://[::1]:8000/a", "http://[::1]:8000/a"),
        ("https://বাংলা.example/পাতা", "https://বাংলা.example/পাতা"),
        ("https://example.com/a@b", "https://example.com/a@b"),  # not a user name there
        ('https://example.com/"q"[1]', 'https://example.com/"q"[1]'),
        ("example.com.", "https://example.com."),
    ],
)
def test_an_address_is_tidied(typed, saved):
    assert clean_url(typed) == saved
    assert clean_url(saved) == saved  # checked again when used


@pytest.mark.parametrize(
    "typed, reason",
    [
        ("", "Type the address"),
        ("   ", "Type the address"),
        ("you tube.com", "no spaces"),
        ("https://example.com/a b", "no spaces"),
        ("https://exam\tple.com", "no spaces"),
        ("https://example.com/\x00", "control"),
        ("https://exa\u200bmple.com", "control"),  # a space nobody can see
        ("ftp://example.com", "http"),
        ("file:///etc/passwd", "http"),
        ("javascript:alert(1)", "http"),
        ("mailto:a@example.com", "http"),
        ("vscode:extension/x", "http"),
        ("https://", "name of a site"),
        ("https:///path", "name of a site"),
        ("http:example.com", "name of a site"),
        ("//example.com", "name of a site"),
        ("youtube", "full address"),
        ("-x", "full address"),
        ("https://user@example.com", "user name or password"),
        ("https://user:secret@example.com", "user name or password"),
        ("example.com@evil.example", "user name or password"),
        ("https://evil.example\\.example.com", "backslash"),
        ("https://exa%6dple.com", "name of a site"),
        ("https://exa<mple.com", "name of a site"),
        ("https://a..example", "name of a site"),
        ("https://example.com:abc", "number after the colon"),
        ("https://example.com:99999", "number after the colon"),
        ("https://[::1", "name of a site"),
        ("https://[nonsense]", "name of a site"),
        ("https://[::1]x", "name of a site"),
        ("example.com/" + "a" * 2000, "too long"),
    ],
)
def test_a_bad_address_is_refused(typed, reason):
    with pytest.raises(Refused, match=reason):
        clean_url(typed)


def test_a_name_is_kept_as_typed_but_for_its_spaces():
    assert website_name("  My   YouTube ") == "My YouTube"


@pytest.mark.parametrize(
    "typed, reason",
    [("", "Type what you say"), ("  !! ", "Type what you say"), ("the", "Type what you say"),
     ("ইউটিউব", "English"), ("a" * 51, "too long")],
)
def test_a_name_that_cannot_be_said_is_refused(typed, reason):
    with pytest.raises(Refused, match=reason):
        website_name(typed)


def test_names_are_compared_as_app_names_are():
    assert same_website("YouTube", "youtube") and same_website("The Verge", "verge")
    assert same_website("GitHub", "git hub") and same_website("WhatsApp", "what's app")
    assert not same_website("Google", "Google Mail") and not same_website("", "")


SITES = {"YouTube": "youtube.com", "Bad": "ftp://example.com", "My Site": "https://mine.example", "Blog": "https://blog.example"}


@pytest.mark.parametrize(
    "said, found",
    [
        ("youtube", ("YouTube", "https://youtube.com")),
        ("you tube", ("YouTube", "https://youtube.com")),
        ("youtube website", ("YouTube", "https://youtube.com")),
        ("youtube site", ("YouTube", "https://youtube.com")),
        ("my site", ("My Site", "https://mine.example")),  # the whole name comes first
        ("blog website", ("Blog", "https://blog.example")),
    ],
)
def test_a_website_is_found_by_its_exact_name(said, found):
    assert find_website(said, SITES) == found


@pytest.mark.parametrize("said", ["", "tube", "youtub", "youtube studio", "website", "bad", "youtube websites"])
def test_nothing_else_is_found(said):
    assert find_website(said, SITES) is None


def test_the_word_website_or_site_asks_for_one():
    assert asks_for_website("youtube website") and asks_for_website("youtube site")
    assert not asks_for_website("youtube") and not asks_for_website("website") and not asks_for_website("sitemap")


def test_opening_hands_the_tidied_address_to_the_browser():
    opened = []

    assert open_website("youtube.com", launch=lambda url: opened.append(url) or True)
    assert opened == ["https://youtube.com"]


def test_opening_says_when_it_could_not():
    opened = []

    def raises(url):
        raise OSError("no browser")

    assert open_website("https://example.com", launch=raises) is False
    assert open_website("https://example.com", launch=lambda url: False) is False
    for bad in ("file:///etc/passwd", "https://a@b.example", "", "-x"):
        assert open_website(bad, launch=lambda url: opened.append(url) or True) is False
    assert opened == []


def test_the_real_browser_is_out_of_reach():
    with pytest.raises(RealDesktop):
        open_website("https://example.com")
