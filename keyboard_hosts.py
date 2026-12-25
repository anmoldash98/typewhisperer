"""Match BlueZ's paired identity, independent of the connection's object path."""
from pathlib import Path
import re

BLUETOOTH_NAME = "Type Whisper Keyboard"
ADAPTER = "/org/bluez/hci0"
PEER = Path(__file__).with_name("keyboard_peer")
KNOWN = PEER.with_name("keyboard_hosts.txt")


def selected():
    return PEER.read_text().strip()


def snapshot(objects):
    paired = set()
    connected = {}
    for path, interfaces in objects.items():
        props = interfaces.get("org.bluez.Device1")
        if not props or not path.startswith(ADAPTER + "/dev_"):
            continue
        # After bonding, Address can change to the identity address while
        # the D-Bus object keeps its original private address in its path.
        address = props["Address"].value.upper()
        identity = None
        if props["Paired"].value and re.fullmatch(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}",address):
            identity = ADAPTER + "/dev_" + address.replace(":", "_")
            paired.add(identity)
        if props["Connected"].value:
            connected[path] = identity
    return paired, connected


def remember(target, paired, path=KNOWN):
    if not target or target not in paired:
        return set()
    hosts = set(path.read_text().splitlines()) if path.exists() else set()
    updated = (hosts & paired) | {target}
    if hosts != updated:
        tmp = path.with_suffix(".tmp")
        tmp.write_text("\n".join(sorted(updated))+"\n")
        tmp.replace(path)
    return updated


def previous_hosts(connected, target, known):
    if target not in known:
        return []
    return [path for path, identity in connected.items() if identity in known and identity != target]


def exclusive(connected, target):
    return bool(target) and list(connected.values()) == [target]


def advertisement(pairing, paired, connected, target):
    """Advertise a name only during explicit pairing. Keep a quiet reconnect path."""
    if pairing:
        return "pair"
    if not target or target not in paired or target in connected.values():
        return "off"
    return "reconnect"


def waiting_reason(target, paired, connected):
    if not target or target not in paired:
        return "Select a saved device in the Device tab."
    if target not in connected.values():
        return f"Connect {BLUETOOTH_NAME} from the selected device."
    if len(connected) > 1:
        return "Multiple connections. Disconnect the other device."
    return ""
