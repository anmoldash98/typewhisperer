"""Selected Bluetooth destination and confirmed, idle-only shutdown."""
from pathlib import Path
import re
import secrets
import subprocess
import time

from pairing import Pairing

PEER = Path(__file__).with_name("keyboard_peer")
PREFIX = "/org/bluez/hci0/dev_"
LOGIN = ["busctl", "--system", "call", "org.freedesktop.login1",
         "/org/freedesktop/login1", "org.freedesktop.login1.Manager"]


def paired():
    result = {}
    output = subprocess.check_output(["bluetoothctl", "devices", "Paired"], text=True, timeout=3)
    for line in output.splitlines():
        match = re.fullmatch(r"Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2}) (.+)", line)
        if match:
            addr, name = match.groups()
            result[PREFIX + addr.replace(":", "_")] = name
    return result


class Controls:
    def __init__(self):
        self.pairing = Pairing()
        self.ticket = None
        self.target = PEER.read_text().strip() if PEER.exists() else ""
        self.generation = secrets.token_hex(12)

    def handle(self, app, action, data):
        if action == "phone/issue":
            return app.phone.issue()
        if action == "phone/revoke":
            return app.phone.revoke()
        if action == "device/list":
            try:
                computers = paired()
            except (OSError, subprocess.SubprocessError):
                computers = None
            return dict(computers=computers, selected=self.target,
                        pairing=self.pairing.status(), phone=app.phone.available)
        with app.lock:
            if action == "device/cancel":
                self.pairing.stop = True
                return {}
            if app.mode != "ready" or self.pairing.active:
                raise ValueError("Finish dictation or pairing first.")
            if action == "device/pair":
                self.pairing.start()
                return {}
            if action == "device/forget":
                target = data.get("target")
                if not isinstance(target, str) or target not in paired() or data.get("confirm") != target:
                    raise ValueError("Confirm the saved device you want to forget.")
                address = target[len(PREFIX):].replace("_", ":")
                subprocess.run(["bluetoothctl", "remove", address], check=True,
                               timeout=4, stdout=subprocess.DEVNULL)
                if target in paired():
                    raise ValueError("The device is still paired. Try again.")
                if self.target == target:
                    tmp = PEER.with_suffix(".new")
                    tmp.write_text("")
                    tmp.replace(PEER)
                    self.target = ""
                    self.generation = secrets.token_hex(12)
                    app.bluetooth_note = "Select a saved device in the Device tab."
                    app.connected = False
                return {}
            if action == "device/select":
                target = data.get("target")
                if not isinstance(target, str) or target not in paired():
                    raise ValueError("Choose a paired computer.")
                tmp = PEER.with_suffix(".new")
                tmp.write_text(target + "\n")
                tmp.replace(PEER)
                self.target = target
                self.generation = secrets.token_hex(12)
                app.bluetooth_note = "Switching devices…"
                app.connected = False
                return {}
            if action == "device/prepare":
                self.ticket = secrets.token_hex(24), time.monotonic()+45, app.version, app.history.summary()["revision"]
                return dict(ticket=self.ticket[0], count=app.history.summary()["count"])
            if action == "device/power":
                ticket, self.ticket = self.ticket, None
                if (not ticket or ticket[0] != data.get("ticket") or time.monotonic() >= ticket[1]
                        or ticket[2:] != (app.version, app.history.summary()["revision"])):
                    raise ValueError("Confirmation expired or data changed. Please confirm again.")
                try:
                    subprocess.run(LOGIN+["PowerOff","b","false"], timeout=5, check=True)
                except (OSError, subprocess.SubprocessError):
                    raise ValueError("Could not confirm shutdown. Check the Pi before unplugging.")
                app.mode = "shutting"
                return {"requested": True}
            raise ValueError("Unknown device action.")
