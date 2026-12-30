# Wi-Fi and Bluetooth switches: design

Asked for by the owner on 2026-12-30.

- "turn on / off Wi-Fi", "turn Wi-Fi on / off", "Wi-Fi on / off", "enable / disable Wi-Fi", "switch ... on / off"; the same with "Bluetooth". The recogniser may write "Wi-Fi", "WiFi", "wifi", "Wi Fi", "blue tooth". A bare "Wi-Fi" or "Bluetooth" is not a command, and neither is a network's or device's name after it.
- Replies: "Wi-Fi is on", "Wi-Fi is off", "Bluetooth is on", "Bluetooth is off", also when it was so already. SARAH works offline, so Wi-Fi can be turned on again by voice.
- Wi-Fi: NetworkManager's `WirelessEnabled` on the system bus. Bluetooth: `BluetoothAirplaneMode` of GNOME's settings daemon on the session bus, as the desktop's own switch does (true means off). No program is started, no password is needed and none is ever asked for.
- What cannot be done: "This computer has no Wi-Fi", "This computer has no Bluetooth", "Wi-Fi is switched off by a key or switch on the computer" (the same for Bluetooth), "I couldn't change Wi-Fi", "I couldn't change Bluetooth".
- Turning Bluetooth off cuts off a Bluetooth headset, mouse or keyboard. The Commands list says so. The popup shows the reply even if the headset is gone.
- SARAH herself still makes no network call.
- Own switch in Settings: `radios`, "Wi-Fi and Bluetooth".
- Allowed in a routine and as the meaning of a correction, as it is easily undone.

Not included: joining a network, pairing a device, airplane mode, mobile data.
