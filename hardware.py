"""Physical controls for the same recorder used by the web dashboard."""
import math
import os
from pathlib import Path
import signal
import socketserver
import subprocess
import sys
import threading
from time import monotonic, sleep

from audio_input import DEVICE, I2S
from corrections import clean_text
from keyboard_client import send_text
from ring import Ring
from live import LiveTake
from live_typing import LiveTyping
from studio import Handler, Studio
from devices import Controls
from phone import Access, TLS, serve_phone

AUTOCORRECT = Path(__file__).with_name("live_autocorrect.json")


def color(mode, connected, t):
    pulse = (1 - math.cos(t * 6)) / 2
    yellow = 6 + round(6 * pulse)
    return {
        "loading": (0, 0, 2 + round(9 * pulse)),
        "ready": (0, 3, 0) if connected else (0, 3, round(7 * pulse)),
        "recording": (12, 0, 0),
        "transcribing": (yellow, int(yellow * .75), 0),
        "typing": (4, 0, 9),
        "discarding": (0, 0, 0),
        "error": (12, 2, 0) if int(t * 6) % 2 else (0, 0, 0),
        "done": (0, 12, 0),
    }.get(mode, (0, 0, 0))


class SubscriptionRecovery:
    """Try one BLE re-registration per stalled connection, never during typing."""
    def __init__(self):
        self.since = None
        self.retried = False

    def due(self, now, idle):
        if self.since is None:
            self.since = now
        if not idle or self.retried or now - self.since < 15:
            return False
        self.retried = True
        return True


class Appliance(Studio):
    def __init__(self):
        super().__init__()
        self.controls = Controls()
        self.phone = Access(TLS/"session.sha256")
        self.cancel = threading.Event()
        self.autocorrect = AUTOCORRECT.exists() and AUTOCORRECT.read_text().strip() == "true"
        self.delivery_note = ""
        self.preview = ""
        self.sending = False
        self.physical = False
        self.connected = False
        self.bluetooth_note = "Checking keyboard…"
        self.last = ""
        self.flash_until = 0
        self.flash = ""
        self.stopped = False

    def indicate(self, name, duration):
        self.flash, self.flash_until = name, monotonic() + duration

    def state(self):
        return dict(super().state(), liveAutocorrect=self.autocorrect, deliveryNote=self.delivery_note, liveTyping=self.physical and self.mode=="recording", preview=self.preview if self.mode in ("recording","transcribing") else "", bluetooth=self.connected, bluetoothNote=self.bluetooth_note, destination=self.controls.generation)

    def handle(self, action, data):
        if action.startswith(("device/", "phone/")):
            try:
                return self.controls.handle(self, action, data)
            except subprocess.SubprocessError:
                raise ValueError("Bluetooth unavailable. Try again.")
        with self.lock:
            if action == "type" and data.get("destination", self.controls.generation) != self.controls.generation:
                raise ValueError("Destination changed. Check the selected computer.")
            if self.mode == "shutting" and action != "state":
                raise ValueError("Shutdown requested.")
            if action == "autocorrect":
                if self.mode != "ready" or type(data.get("enabled")) is not bool:
                    raise ValueError("Change Live Autocorrect while idle.")
                tmp = AUTOCORRECT.with_suffix(".tmp")
                tmp.write_text("true" if data["enabled"] else "false")
                tmp.replace(AUTOCORRECT)
                self.autocorrect = data["enabled"]
                return self.state()
            if action == "record" and self.mode == "ready":
                self.cancel.clear()
                self.physical = False
            if action == "type" and self.mode == "ready":
                self.cancel.clear()
            if action in ("stop", "discard") and self.mode == "recording":
                self.stopped = action == "stop"
                if action == "discard":
                    self.cancel.set()
            if action == "clear" and self.mode == "ready":
                self.last = ""
                self.delivery_note = ""
            return super().handle(action, data)

    def press(self, pin):
        with self.lock:
            if pin == 27:
                self.cancel.set()
                if self.mode == "recording":
                    self.handle("discard", {})
                return
            if self.mode == "ready":
                self.flash_until = 0
                if pin == 17:
                    self.handle("record", {})
                    self.physical = True
                    self.stopped = False
                elif pin == 22 and self.last:
                    self.handle("type", {"text": self.last})
                elif pin == 22:
                    self.indicate("error", 1)
            elif self.mode == "recording" and pin == 17:
                self.handle("stop", {})

    def record(self, read_fd):
        from dictate import capture, decode, RATE
        # The button sets physical while holding this lock, after starting the thread.
        with self.lock:
            physical = self.physical
            generation = self.controls.generation

        def send_chunk(chunk):
            if generation != self.controls.generation:
                raise ValueError("Keyboard destination changed. Typing stopped.")
            self.sending = True
            try:
                send_text(chunk, self.cancel)
            finally:
                self.sending = False

        def report(message):
            self.error = message + " Check the transcript before retyping."

        output = LiveTyping(send_chunk, self.cancel, report, self.autocorrect) if physical else None

        def preview(raw, final):
            self.preview = clean_text(raw)
            if output and self.mode == "recording":
                output.update(self.preview, final)

        live = LiveTake(lambda audio: decode(self.recognizer, audio), preview, self.cancel)
        try:
            samples = capture(DEVICE, read_fd, lambda v: setattr(self, "level", v), on_pcm=live.feed)
            with self.lock:
                if samples is None or self.cancel.is_set() or self.mode == "discarding":
                    return
                self.mode = "transcribing"
                start = monotonic()
            raw, elapsed = live.finish(samples)
            if self.cancel.is_set():
                return
            if not raw:
                raise ValueError("No speech recognized.")
            self.cancel.wait(max(0, .18 - (monotonic()-start)))
            with self.lock:
                if self.cancel.is_set():
                    return
                self.raw, self.seconds, self.elapsed = raw, len(samples)/RATE, elapsed
                self.version += 1
                self.delivery_note = ("Full recording check unavailable. Used phrase recognition."
                                      if live.used_fallback else "")
                self.last = clean_text(raw)
                self.keep_take(samples, self.last, "Button" if self.physical else "Web")
                # A timeout never flushes the outstanding tail.
                if not output or not self.stopped:
                    if output:
                        self.cancel.set()
                        self.error = "Time limit reached. Check the transcript for unsent words."
                    self.indicate("done", .45)
                    return
                self.mode = "typing"
            output.finish(self.last)
            if not self.cancel.is_set():
                if output.revised:
                    self.delivery_note = (self.delivery_note + " Earlier text in your app may differ from this final transcript.").strip()
                self.indicate("done", .45)
        except Exception as exc:
            self.fail(exc)
        finally:
            if output and output.thread.is_alive():
                self.cancel.set()
                output.close()
            if live.worker.is_alive():
                live.close(discard=True)
            with self.lock:
                self.preview = ""
                os.close(read_fd)
                os.close(self.pipe)
                self.pipe = None
                self.level = 0
                self.mode = "ready"

    def fail(self, exc):
        self.error = str(exc)
        print("Operation failed:", type(exc).__name__, flush=True)
        self.indicate("error", 2.5)

    def emit(self, text):
        if not self.cancel.is_set():
            send_text(text, self.cancel)
            if not self.cancel.is_set():
                self.indicate("done", .45)

    def type_text(self, text):
        try:
            self.emit(text)
        except Exception as exc:
            self.fail(exc)
        finally:
            self.mode = "ready"

    def probe(self):
        recovery = SubscriptionRecovery()
        while True:
            generation = self.controls.generation
            if self.mode != "typing" and not self.sending:
                try:
                    send_text("")
                    note = ""
                except RuntimeError as exc:
                    note = str(exc)
                except OSError:
                    note = "Keyboard service reconnecting…"
                with self.lock:
                    if generation != self.controls.generation or self.mode == "typing" or self.sending:
                        continue
                    self.connected = not note
                    self.bluetooth_note = note
                    if note == "Connected. Waiting for keyboard input to be enabled.":
                        if recovery.due(monotonic(), self.mode == "ready" and not self.controls.pairing.active):
                            print("Refreshing stalled Bluetooth keyboard subscription.")
                            try:
                                subprocess.run(["systemctl", "--user", "--no-block",
                                                "restart", "typewhisperer-ble.service"],
                                               timeout=2, check=True)
                            except (OSError, subprocess.SubprocessError):
                                print("Keyboard refresh failed.")
                    else:
                        recovery = SubscriptionRecovery()
            sleep(.4)


def serve(app):
    address = Path(os.environ["XDG_RUNTIME_DIR"]) / "typewhisperer-web.sock"
    address.unlink(missing_ok=True)
    server = socketserver.ThreadingUnixStreamServer(str(address), Handler)
    server.app = app
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    # Use distribution GPIO/SPI bindings with the speech virtual environment.
    sys.path.append("/usr/lib/python3/dist-packages")
    from gpiozero import Button
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    os.umask(0o077)
    app = Appliance()
    ring = Ring()
    buttons = {}
    try:
        ring.show(0,0,6)
        for pin in (17,27,22):
            buttons[pin] = Button(pin, pull_up=True, bounce_time=.06)
        previous = {pin:b.is_pressed for pin,b in buttons.items()}
        server = serve(app)
        threading.Thread(target=serve_phone,args=(app,),daemon=True).start()
        threading.Thread(target=app.probe,daemon=True).start()
        threading.Thread(target=app.load,daemon=True).start()
        last = None
        last_check = 0
        while True:
            now = monotonic()
            if app.mode == "failed":
                ring.show(12,2,0)
                sleep(1)
                raise RuntimeError("Speech model failed to load")
            if now-last_check >= 1:
                last_check = now
                app.expire_reviews()
                available = Path("/proc/asound/sndrpigooglevoi" if DEVICE == I2S else "/proc/asound/Microphone").exists()
            for pin,b in buttons.items():
                down = b.is_pressed
                if down and not previous[pin] and (available or pin == 27):
                    app.press(pin)
                previous[pin] = down
            mode = app.mode
            if mode == "ready":
                if not available:
                    mode = "error"
                elif now < app.flash_until:
                    mode = app.flash
            rgb = color(mode,app.connected,now)
            if last != rgb:
                ring.show(*rgb)
                last = rgb
            sleep(.015)
    finally:
        app.cancel.set()
        for button in buttons.values():
            button.close()
        ring.close()


if __name__ == "__main__":
    main()
