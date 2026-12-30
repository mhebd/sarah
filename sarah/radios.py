"""Wi-Fi and Bluetooth switches, as the desktop's own switches make them."""

from sarah.outcome import Outcome, dbus_call

NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
NM_DEVICE = "org.freedesktop.NetworkManager.Device"
WIFI_DEVICE = 2  # NetworkManager's device type for Wi-Fi
RFKILL = "org.gnome.SettingsDaemon.Rfkill"
RFKILL_PATH = "/org/gnome/SettingsDaemon/Rfkill"
PROPERTIES = "org.freedesktop.DBus.Properties"

NO_WIFI = Outcome(False, "This computer has no Wi-Fi")
NO_BLUETOOTH = Outcome(False, "This computer has no Bluetooth")
WIFI_BLOCKED = Outcome(False, "Wi-Fi is switched off by a key or switch on the computer")
BLUETOOTH_BLOCKED = Outcome(False, "Bluetooth is switched off by a key or switch on the computer")


def _flag(props: dict, key: str) -> bool:
    if type(props[key]) is not bool:
        raise ValueError(key)
    return props[key]


def wifi(on: bool, call=dbus_call) -> Outcome:
    try:
        from gi.repository import GLib

        props = call(NM, NM_PATH, PROPERTIES, "GetAll", "(s)", (NM,), system=True)[0]
        devices = props["AllDevices"] if "AllDevices" in props else props["Devices"]
        if not any(
            call(NM, path, PROPERTIES, "Get", "(ss)", (NM_DEVICE, "DeviceType"), system=True)[0] == WIFI_DEVICE
            for path in devices
        ):
            return NO_WIFI
        if not _flag(props, "WirelessHardwareEnabled") and on:
            return WIFI_BLOCKED
        call(NM, NM_PATH, PROPERTIES, "Set", "(ssv)", (NM, "WirelessEnabled", GLib.Variant("b", on)), system=True)
    except Exception:
        return Outcome(False, "I couldn't change Wi-Fi")
    return Outcome(True, f"Wi-Fi is {'on' if on else 'off'}")


def bluetooth(on: bool, call=dbus_call) -> Outcome:
    try:
        from gi.repository import GLib

        props = call(RFKILL, RFKILL_PATH, PROPERTIES, "GetAll", "(s)", (RFKILL,))[0]
        if not _flag(props, "BluetoothHasAirplaneMode"):
            return NO_BLUETOOTH
        if _flag(props, "BluetoothHardwareAirplaneMode") and on:
            return BLUETOOTH_BLOCKED
        call(RFKILL, RFKILL_PATH, PROPERTIES, "Set", "(ssv)", (RFKILL, "BluetoothAirplaneMode", GLib.Variant("b", not on)))
    except Exception:
        return Outcome(False, "I couldn't change Bluetooth")
    return Outcome(True, f"Bluetooth is {'on' if on else 'off'}")
