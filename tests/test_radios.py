import pytest
from gi.repository import GLib

from sarah import radios
from sarah.outcome import Outcome

PROPERTIES = "org.freedesktop.DBus.Properties"
NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
NM_DEVICE = "org.freedesktop.NetworkManager.Device"
WIFI_PATH = "/org/freedesktop/NetworkManager/Devices/1"
WIRED_PATH = "/org/freedesktop/NetworkManager/Devices/2"
WIFI = {WIFI_PATH: {"DeviceType": 2}}
WIRED = {WIRED_PATH: {"DeviceType": 1}}
RFKILL = "org.gnome.SettingsDaemon.Rfkill"
RFKILL_PATH = "/org/gnome/SettingsDaemon/Rfkill"


def _plain(arg):
    return (arg.get_type_string(), arg.unpack()) if isinstance(arg, GLib.Variant) else arg


class Bus:
    """Answers like the D-Bus services do, and keeps every call sent to it."""

    def __init__(self, props: dict, devices: dict | None = None):
        self.props, self.devices, self.broken = props, devices or {}, ""
        self.sent = []

    def __call__(self, name, path, interface, method, signature="()", args=(), **kwargs):
        self.sent.append((name, path, interface, method, signature, tuple(_plain(a) for a in args), kwargs))
        if method == self.broken:
            raise OSError("no answer")
        if method == "GetAll":
            return (dict(self.props),)
        if method == "Get":
            return (self.devices[path][args[1]],)
        assert (method, signature) == ("Set", "(ssv)")
        self.props[args[1]] = args[2].unpack()
        return ()

    def sets(self):
        return [sent for sent in self.sent if sent[3] == "Set"]


def wifi_bus(enabled=False, hardware=True, devices=WIFI) -> Bus:
    props = {"WirelessEnabled": enabled, "WirelessHardwareEnabled": hardware, "AllDevices": list(devices)}
    return Bus(props, devices)


def bluetooth_bus(airplane=False, hardware=False, has=True) -> Bus:
    return Bus({
        "BluetoothHasAirplaneMode": has,
        "BluetoothHardwareAirplaneMode": hardware,
        "BluetoothAirplaneMode": airplane,
    })


@pytest.mark.parametrize("on, before, word", [(True, False, "on"), (False, True, "off")])
def test_wifi_switch(on, before, word):
    bus = wifi_bus(enabled=before)

    assert radios.wifi(on, call=bus) == Outcome(True, f"Wi-Fi is {word}")
    assert bus.props["WirelessEnabled"] is on
    assert bus.sent == [
        (NM, NM_PATH, PROPERTIES, "GetAll", "(s)", (NM,), {"system": True}),
        (NM, WIFI_PATH, PROPERTIES, "Get", "(ss)", (NM_DEVICE, "DeviceType"), {"system": True}),
        (NM, NM_PATH, PROPERTIES, "Set", "(ssv)", (NM, "WirelessEnabled", ("b", on)), {"system": True}),
    ]


@pytest.mark.parametrize("on, airplane_before, word", [(True, True, "on"), (False, False, "off")])
def test_bluetooth_switch(on, airplane_before, word):
    bus = bluetooth_bus(airplane=airplane_before)

    assert radios.bluetooth(on, call=bus) == Outcome(True, f"Bluetooth is {word}")
    assert bus.props["BluetoothAirplaneMode"] is (not on)
    assert bus.sent == [
        (RFKILL, RFKILL_PATH, PROPERTIES, "GetAll", "(s)", (RFKILL,), {}),
        (RFKILL, RFKILL_PATH, PROPERTIES, "Set", "(ssv)", (RFKILL, "BluetoothAirplaneMode", ("b", not on)), {}),
    ]


@pytest.mark.parametrize("devices", [WIRED, {}])
@pytest.mark.parametrize("on", [True, False])
def test_no_wifi_device(on, devices):
    bus = wifi_bus(devices=devices)

    assert radios.wifi(on, call=bus) == Outcome(False, "This computer has no Wi-Fi")
    assert bus.sets() == []


def test_wifi_reads_the_devices_property_when_all_devices_is_not_there():
    bus = wifi_bus()
    bus.props["Devices"] = bus.props.pop("AllDevices")

    assert radios.wifi(True, call=bus) == Outcome(True, "Wi-Fi is on")


@pytest.mark.parametrize("on", [True, False])
def test_no_bluetooth(on):
    bus = bluetooth_bus(has=False)

    assert radios.bluetooth(on, call=bus) == Outcome(False, "This computer has no Bluetooth")
    assert bus.sets() == []


def test_wifi_blocked_by_a_switch_on_the_computer_cannot_be_turned_on():
    bus = wifi_bus(enabled=False, hardware=False)

    assert radios.wifi(True, call=bus) == Outcome(
        False, "Wi-Fi is switched off by a key or switch on the computer")
    assert bus.sets() == []


def test_wifi_blocked_by_a_switch_on_the_computer_answers_off_as_off():
    bus = wifi_bus(enabled=True, hardware=False)

    assert radios.wifi(False, call=bus) == Outcome(True, "Wi-Fi is off")
    assert bus.props["WirelessEnabled"] is False


def test_bluetooth_blocked_by_a_switch_on_the_computer_cannot_be_turned_on():
    bus = bluetooth_bus(airplane=True, hardware=True)

    assert radios.bluetooth(True, call=bus) == Outcome(
        False, "Bluetooth is switched off by a key or switch on the computer")
    assert bus.sets() == []


def test_bluetooth_blocked_by_a_switch_on_the_computer_answers_off_as_off():
    bus = bluetooth_bus(airplane=False, hardware=True)

    assert radios.bluetooth(False, call=bus) == Outcome(True, "Bluetooth is off")
    assert bus.props["BluetoothAirplaneMode"] is True


@pytest.mark.parametrize("broken", ["GetAll", "Set"])
def test_wifi_that_cannot_be_read_or_set(broken):
    bus = wifi_bus()
    bus.broken = broken

    assert radios.wifi(True, call=bus) == Outcome(False, "I couldn't change Wi-Fi")
    assert bus.props["WirelessEnabled"] is False


@pytest.mark.parametrize("broken", ["GetAll", "Set"])
def test_bluetooth_that_cannot_be_read_or_set(broken):
    bus = bluetooth_bus()
    bus.broken = broken

    assert radios.bluetooth(True, call=bus) == Outcome(False, "I couldn't change Bluetooth")
    assert bus.props["BluetoothAirplaneMode"] is False


@pytest.mark.parametrize("key", ["WirelessHardwareEnabled", "AllDevices"])
def test_wifi_answer_with_a_missing_property(key):
    bus = wifi_bus()
    del bus.props[key]

    assert radios.wifi(True, call=bus) == Outcome(False, "I couldn't change Wi-Fi")
    assert bus.sets() == []


@pytest.mark.parametrize("key", ["BluetoothHasAirplaneMode", "BluetoothHardwareAirplaneMode"])
def test_bluetooth_answer_with_a_missing_property(key):
    bus = bluetooth_bus()
    del bus.props[key]

    assert radios.bluetooth(True, call=bus) == Outcome(False, "I couldn't change Bluetooth")
    assert bus.sets() == []


def test_a_strange_answer_is_not_trusted():
    bus = wifi_bus()
    bus.props["WirelessHardwareEnabled"] = "yes"

    assert radios.wifi(True, call=bus) == Outcome(False, "I couldn't change Wi-Fi")
    assert bus.sets() == []
