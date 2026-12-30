"""The user's own websites: checking an address, finding one by its name, and opening it."""

import ipaddress
import re
import unicodedata
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

from sarah.apps import can_be_heard, spoken_name
from sarah.intent import Refused

MAX_URL = 2000  # characters
MAX_NAME = 50
_SITE_WORDS = {"website", "site"}
# "example.com:8080" is a host and its port, not a scheme
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:(?!\d+(?:[/?#]|$))")
_NO_SITE = "That has no name of a site in it. Type one such as youtube.com."


def _is_host(netloc: str, hostname: str) -> bool:
    if netloc.startswith("["):
        if not re.fullmatch(r"\[[^\]%]+\](:\d*)?", netloc):
            return False
        try:
            return ipaddress.ip_address(hostname).version == 6
        except ValueError:
            return False
    labels = netloc.partition(":")[0].removesuffix(".").split(".")
    # letters and marks of any language, for names such as বাংলা.example
    return all(label and all(c in "-_" or unicodedata.category(c)[0] in "LMN" for c in label) for label in labels)


def clean_url(text: str) -> str:
    """The address to save or open, or `Refused` with the reason.

    Only http and https, with a host and no user name or password; `https://` is added when
    there is no scheme.
    """
    url = text.strip()
    if not url:
        raise Refused("Type the address, such as youtube.com.")
    if any(c.isspace() for c in url):
        raise Refused("An address has no spaces in it.")
    if any(unicodedata.category(c)[0] == "C" for c in url):
        raise Refused("That address holds a control or invisible character.")
    if "\\" in url:  # browsers read it as "/", so the host would not be the one checked
        raise Refused("An address cannot hold a backslash.")
    typed_scheme = _SCHEME.match(url) is not None
    if not typed_scheme:
        url = f"https://{url}"
    if len(url) > MAX_URL:
        raise Refused("That address is too long.")
    scheme, _, rest = url.partition(":")
    if scheme.lower() not in ("http", "https"):
        raise Refused("Only addresses that start with http:// or https:// can be opened.")
    if not rest.startswith("//"):
        raise Refused(_NO_SITE)
    try:
        parts = urlsplit(url)
    except ValueError:  # such as an unclosed [
        raise Refused(_NO_SITE) from None
    if not parts.netloc:
        raise Refused(_NO_SITE)
    if "@" in parts.netloc:
        raise Refused("An address with a user name or password in it is not allowed.")
    try:
        parts.port
    except ValueError:
        raise Refused("The number after the colon in that address is not a port.") from None
    if not _is_host(parts.netloc, parts.hostname or ""):
        raise Refused(_NO_SITE)
    # typed without a scheme, a single word is more likely half an address than a host
    host = (parts.hostname or "").removesuffix(".")
    if not typed_scheme and "." not in host and ":" not in host and host != "localhost":
        raise Refused("Type the full address, such as youtube.com.")
    return f"{scheme.lower()}:{rest}"


def website_name(text: str) -> str:
    """The name to save a website under, or `Refused` with the reason."""
    name = " ".join("".join(c for c in text if c.isspace() or unicodedata.category(c)[0] != "C").split())
    if not spoken_name(name):
        raise Refused("Type what you say, such as “YouTube”.")
    if not can_be_heard(name):
        raise Refused("Type the name in English; SARAH only hears English.")
    if len(name) > MAX_NAME:
        raise Refused("That name is too long.")
    return name


def same_website(one: str, other: str) -> bool:
    """Whether the two names are said alike; spaces do not count, as in "you tube"."""
    first, second = (spoken_name(name).replace(" ", "") for name in (one, other))
    return bool(first) and first == second


def asks_for_website(said: str) -> bool:
    """Whether "website" or "site" follows the name, so no app or folder is meant."""
    words = spoken_name(said).split()
    return len(words) > 1 and words[-1] in _SITE_WORDS


def find_website(said: str, websites: Mapping[str, str]) -> tuple[str, str] | None:
    """The name and address of the website called exactly `said`, or None.

    "website" or "site" after the name is left out. An entry whose address does not pass
    `clean_url` is ignored, as the file can be edited by hand.
    """
    wanted = [said]
    if asks_for_website(said):
        wanted.append(spoken_name(said).rsplit(" ", 1)[0])
    for asked in wanted:  # the whole name first: a website may be called "My Site"
        for name, address in websites.items():
            if same_website(name, asked):
                try:
                    return name, clean_url(address)
                except Refused:
                    pass
    return None


def _launch_uri(url: str) -> bool:
    from gi.repository import Gio

    # as folders are opened: the desktop's default browser, started without a shell and without
    # waiting for it, and the address handed over as data rather than as part of a command line
    return Gio.AppInfo.launch_default_for_uri(url, None)


def open_website(address: str, launch: Callable[[str], bool] = _launch_uri) -> bool:
    """Open the address in the default browser; False if it may not or could not be opened."""
    try:
        return bool(launch(clean_url(address)))
    except Exception:  # a bad address, no browser, or it would not start
        return False
