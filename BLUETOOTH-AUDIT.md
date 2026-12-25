# Bluetooth investigation, 13 December 2026

Tested on this Raspberry Pi 5 running BlueZ 5.82-1.1+rpt2 with the paired MacBook Pro and the INMP441 recorder. No speech or review contents were needed.

## What happened

| Symptom | Evidence | Change |
| --- | --- | --- |
| Keyboard appears outside pairing | The application explicitly set Discoverable true and supplied Magic Keyboard as LocalName even with adapter pairing off. | Only the pairing advertisement includes the name. When the selected device is connected, advertising stops. When disconnected, a saved host can reconnect through a non-discoverable advertisement without a local name. |
| Pairing code goes missing | The Mac logged a passkey display request followed by a timeout. The Pi saw the request. The cause of the missing macOS dialog is unknown. | Kept the already working code-free Just Works flow. Added a 90-second BlueZ timeout in addition to the application timer. Destination selection is separate. |
| Bluetooth link drops about every 31 seconds | Three Pi-initiated disconnects in 78 seconds cited Authentication Failure. The same attribute returned Insufficient Authentication on every reconnect. The Mac exposed the Bluetooth MIDI I/O characteristic at that handle and BlueZ logged MIDI read failures. | Disabled only the Pi Bluetooth MIDI plugin. The link stayed up across multiple former failure intervals. This is strong evidence for the MIDI interaction. It does not establish why the daemon itself crashed. |
| Keyboard disappears after a daemon crash | Two bluetoothd segmentation faults this boot. The old process could keep running after BlueZ lost the keyboard registration. | Check the D-Bus owner. On change, exit for systemd to re-register both HID and advertising. A controlled BlueZ restart restored keyboard input in six seconds. |
| Lag or misleading readiness | Probes every two seconds, dashboard device list every two seconds, a 550 ms minimum processing phase, and two 16 ms pauses per character. Concurrent checks could reject a real request as busy. | Probe every 400 ms and refresh the list every 850 ms on the Device tab. Minimum processing phase is 180 ms. Use 8 ms report gaps and serialize short checks. Never queue a second dictation. |
| Switching devices | A previously selected device could reconnect and trigger repeated disconnect commands. An old probe could report success after the destination changed. | Retry at most once per five seconds per pending host and ignore stale probe results. Keep the exclusive selected-host check on every character. |

## Measurements

- Before changes, 114 printable characters took 3.816 seconds to emit and matched TextEdit. A destination check took 0.62 ms median and 0.69 ms at the 95th percentile. The pauses dominated.
- Initial fast test during the disconnect loop was incomplete. After the MIDI change, 342 printable characters took 5.954 seconds to emit and matched the new TextEdit document exactly. This measures sender elapsed time, with separate verification at the receiver. It excludes speech recognition and the web UI's intentional countdown.
- A deliberate disconnect took 2.76 seconds to close and the Mac automatically resubscribed by 5.81 seconds from the request. No re-pairing was required.
- Before the concurrency fix, 22 of 30 simultaneous empty probes reported busy. Afterward 30 of 30 passed, repeated successfully. The final pairing open/close test changed the advertisement count from zero to one and back to zero.
- The final 65.1-second run passed 257 of 257 readiness checks with the same Bluetooth daemon.
- All 40 tests passed on the Pi. A live switch to the iPhone was not tested because only the Mac was bonded. The suite covers rotating addresses, multiple simultaneous hosts, a destination race and disconnect backoff. A short test cannot guarantee an uninterrupted workday.

## Operating notes

Pair only in a trusted place. Just Works does not authenticate a code. An unfamiliar device could try to pair during the window. Check the name and suffix before selecting a destination. A cached My Devices listing can remain visible while advertising is off. A raw Bluetooth scanner can still see the reconnect signal.

The Pi service override and undo instructions are in [README.md](README.md). The default report gap can be restored to 16 ms by setting TYPEWHISPERER_REPORT_MS=16 in the keyboard service environment and restarting the service. Run the full tests with ~/dictation-venv/bin/python -m unittest from ~/typewhisperer.

[BlueZ advertisement properties](https://manpages.debian.org/trixie/bluez/org.bluez.LEAdvertisement.5.en.html) explain why the old explicit discoverability flag overrode the adapter. [BlueZ adapter properties](https://manpages.debian.org/trixie/bluez/org.bluez.Adapter.5.en.html) cover the separate pairing controls. The [MIDI transport guide](https://midi.to/docs/transports/) identifies the MIDI characteristic.
