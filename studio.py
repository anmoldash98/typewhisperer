"""Pi-side dictation UI. Served only through the user's private SSH socket."""
import json
import os
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import vocabulary
from accuracy import History
from audio_input import LABEL
from corrections import clean_text, read_rules, save_rules, read_fillers, save_fillers
from keyboard_client import send_text

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1:8765"
ASSETS = {"/vocabulary.js": ("vocabulary.js", "text/javascript"),
          "/vocabulary.css": ("vocabulary.css", "text/css"),
          "/device.js": ("device.js", "text/javascript"),
          "/login.js": ("login.js", "text/javascript"),
          "/passkey.js": ("passkey.js", "text/javascript"),
          "/device.css": ("device.css", "text/css"),
          "/review.js": ("review.js", "text/javascript"),
          "/review.css": ("review.css", "text/css"),
          "/": ("index.html", "text/html"), "/ui.js": ("ui.js", "text/javascript"),
          "/ui.css": ("ui.css", "text/css")}


class Studio:
    def __init__(self):
        self.lock = threading.RLock()
        self.mode = "loading"
        self.error = ""
        self.level = self.started = self.seconds = self.elapsed = 0
        self.remove_fillers = read_fillers()
        self.raw = ""
        self.version = 0
        self.pipe = None
        self.recognizer = None
        self.vocabulary = vocabulary.read()
        self.history = History()
        self.capture_session = None

    def load(self):
        try:
            from speech import load_recognizer
            self.recognizer = load_recognizer(settings=self.vocabulary)
            self.mode = "ready"
        except Exception as exc:
            self.error = str(exc)
            self.mode = "failed"

    def expire_reviews(self):
        with self.lock:
            self.history.prune()
            if self.mode == "ready" and self.history.expired_version == self.version:
                self.handle("clear", {})

    def state(self):
        rules = read_rules()
        return dict(history=self.history.summary(), mic=LABEL, mode=self.mode, error=self.error, level=self.level, rules=rules,
                    seconds=time.monotonic()-self.started if self.mode == "recording" else self.seconds,
                    elapsed=self.elapsed, version=self.version, raw=self.raw,
                    removeFillers=self.remove_fillers, vocabulary=self.vocabulary,
                    text=clean_text(self.raw, rules, remove_fillers=self.remove_fillers))

    def record(self, read_fd):
        try:
            from dictate import capture, decode, DEVICE, RATE
            samples = capture(DEVICE, read_fd, lambda v: setattr(self, "level", v))
            with self.lock:
                if samples is None or self.mode == "discarding":
                    return
                self.mode = "transcribing"
            raw, elapsed = decode(self.recognizer, samples)
            if not raw:
                raise ValueError("No speech recognized. Check the microphone and try again.")
            with self.lock:
                self.raw, self.seconds, self.elapsed = raw, len(samples)/RATE, elapsed
                self.version += 1
                self.keep_take(samples, clean_text(raw), "Web")
        except Exception as exc:
            self.error = str(exc)
        finally:
            with self.lock:
                os.close(read_fd)
                os.close(self.pipe)
                self.pipe = None
                self.level = 0
                self.mode = "ready"

    def type_text(self, text):
        try:
            send_text(text)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.mode = "ready"

    def keep_take(self, samples, output, source):
        if self.capture_session:
            try:
                self.history.add(self.capture_session, samples, self.raw, output, self.elapsed,
                                 source, self.version)
            except Exception:
                self.history.warning = "A take could not be saved. Capture stopped."
                self.history.stop()

    def review(self, action, data):
        h = self.history
        h.prune()
        if action == "start":
            if self.mode != "ready" or h.session:
                raise ValueError("Wait until the recorder is idle and capture is off.")
            h.start(data.get("hours"))
        elif action == "stop":
            h.stop()
        elif action == "erase":
            if self.mode != "ready":
                raise ValueError("Finish your current take first.")
            h.stop()
            h.items.clear()
            h.used = h.evicted = 0
            h.warning = ""
            self.handle("clear", {})
        elif action in ("clip", "audio", "save", "reset", "delete"):
            item = h.get(data.get("id"))
            if action == "clip":
                return item.details()
            if action == "audio":
                return item.audio()
            if action == "delete":
                if item.version == self.version:
                    if self.mode != "ready":
                        raise ValueError("Finish your current take first.")
                    self.handle("clear", {})
                h.delete(item.id)
            else:
                if action == "save":
                    item.score(data.get("reference"))
                else:
                    item.review = None
                h.revision += 1
        elif action != "list":
            raise ValueError("Unknown review action.")
        return h.report()

    def handle(self, action, data):
        with self.lock:
            if action.startswith("review/"):
                return self.review(action[7:], data)
            if action == "state":
                return self.state()
            if action == "rules":
                if data.get("before") != read_rules():
                    raise ValueError("Dictionary changed in another window. Try again.")
                save_rules(data.get("rules"))
            elif action in ("stop", "discard") and self.mode == "recording":
                os.write(self.pipe, b"c" if action == "discard" else b"\n")
                self.mode = "discarding" if action == "discard" else "transcribing"
            elif self.mode != "ready":
                raise ValueError("Wait for the current operation to finish.")
            elif action == "vocabulary":
                if data.get("before") != self.vocabulary:
                    raise ValueError("Vocabulary changed in another window. Please try again.")
                settings = vocabulary.validate(data.get("settings"))
                updated = self.recognizer.updated(settings)
                vocabulary.save(settings)
                self.recognizer = updated
                self.vocabulary = settings
            elif action == "fillers":
                save_fillers(data.get("enabled"))
                self.remove_fillers = data["enabled"]
            elif action == "record":
                self.history.prune()
                self.capture_session = self.history.session
                read_fd, self.pipe = os.pipe()
                self.started, self.mode, self.error = time.monotonic(), "recording", ""
                threading.Thread(target=self.record, args=(read_fd,), daemon=True).start()
            elif action == "clear":
                self.raw, self.error, self.seconds, self.elapsed = "", "", 0, 0
                self.version += 1
            elif action == "type":
                text = data.get("text")
                if not isinstance(text, str) or not text.strip() or len(text) > 4000:
                    raise ValueError("Send between 1 and 4,000 characters.")
                self.mode, self.error = "typing", ""
                threading.Thread(target=self.type_text, args=(text,), daemon=True).start()
            else:
                raise ValueError("That control is unavailable right now.")
            return self.state()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, payload, kind="application/json", code=200):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        if getattr(self, "session_cookie", None):
            self.send_header("Set-Cookie", self.session_cookie)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/favicon.ico":
            return self.reply(b"", "image/x-icon", 204)
        if self.headers.get("Host") != getattr(self, "host", HOST) or self.path not in ASSETS:
            return self.reply({}, code=404)
        file, kind = ASSETS[self.path]
        self.reply((ROOT / "web" / file).read_bytes(), kind)

    def allowed(self):
        return (self.headers.get("Host") == getattr(self, "host", HOST)
                and self.headers.get("Origin") == getattr(self, "origin", "http://" + HOST)
                and self.headers.get("X-Typewhisperer") == "1" and self.path.startswith("/api/"))

    def do_POST(self):
        if not self.allowed():
            return self.reply({}, code=403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1048576:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Expected a request object.")
            if self.path == "/api/type" and hasattr(self.server.app, "controls") and "destination" not in data:
                raise ValueError("Reload the dashboard before typing.")
            result = self.server.app.handle(self.path[5:], data)
        except (ValueError, OSError) as exc:
            return self.reply({"message": str(exc)}, code=400)
        self.reply(result, "audio/wav" if isinstance(result, bytes) else "application/json")


if __name__ == "__main__":
    import fcntl
    os.umask(0o077)
    address = Path(os.environ["XDG_RUNTIME_DIR"]) / "typewhisperer-web.sock"
    with address.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        address.unlink(missing_ok=True)
        with socketserver.ThreadingUnixStreamServer(str(address), Handler) as server:
            server.app = Studio()
            threading.Thread(target=server.app.load, daemon=True).start()
            while True:
                server.timeout = 2
                server.handle_request()
                server.app.expire_reviews()
