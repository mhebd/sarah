import pytest

from sarah import folders
from sarah.folders import Folder, find, open_folder

PLACES = {
    "DOWNLOAD": "/home/x/Downloads", "DOCUMENTS": "/home/x/Documents", "PICTURES": "/home/x/Pictures",
    "MUSIC": "/home/x/Music", "VIDEOS": "/home/x/Videos", "DESKTOP": "/home/x/Desktop", "HOME": "/home/x",
}


def found(name, places=PLACES, is_dir=lambda path: True):
    return find(name, special=places.get, is_dir=is_dir)


@pytest.mark.parametrize(
    "said, name",
    [("downloads", "Downloads"), ("download", "Downloads"), ("documents", "Documents"), ("document", "Documents"),
     ("pictures", "Pictures"), ("picture", "Pictures"), ("music", "Music"), ("videos", "Videos"),
     ("video", "Videos"), ("desktop", "Desktop"), ("home", "Home"), ("  Downloads ", "Downloads")],
)
def test_the_users_own_folders(said, name):
    key = "DOWNLOAD" if name == "Downloads" else name.upper()

    assert found(said) == Folder(name, PLACES[key])


@pytest.mark.parametrize("said", ["", "musics", "homes", "desktops", "etc", "/etc", "..", "templates", "my downloads"])
def test_nothing_else(said):
    assert found(said) is None


def test_a_folder_that_is_not_set_or_not_there():
    assert found("music", places={"HOME": "/home/x"}) is None
    assert found("music", is_dir=lambda path: False) is None


def test_a_folder_switched_off_points_at_home():
    places = PLACES | {"MUSIC": "/home/x/"}

    assert found("music", places=places) is None
    assert found("home", places=places) == Folder("Home", "/home/x")


def test_an_error_looking_is_no_folder():
    def special(key):
        raise OSError("no GLib")

    assert find("music", special=special) is None


def test_the_real_lookup_knows_home():
    assert folders._special_dir("HOME")


def test_open_hands_a_file_uri_to_the_default_app(tmp_path):
    (tmp_path / "My Music").mkdir()
    opened = []

    assert open_folder(Folder("Music", str(tmp_path / "My Music")), launch=lambda uri: opened.append(uri) or True)
    assert opened == [(tmp_path / "My Music").as_uri()]


def test_open_says_when_it_could_not(tmp_path):
    def raises(uri):
        raise OSError("no handler")

    assert open_folder(Folder("Music", str(tmp_path)), launch=raises) is False
    assert open_folder(Folder("Music", str(tmp_path)), launch=lambda uri: False) is False
    assert open_folder(Folder("Music", str(tmp_path / "gone")), launch=lambda uri: True) is False


def test_knows_the_names_of_the_folders():
    assert all(folders.is_folder_name(name) for name in ("downloads", "Download", " home ", "videos"))
    assert not any(folders.is_folder_name(name) for name in ("", "shared", "color switcher"))
