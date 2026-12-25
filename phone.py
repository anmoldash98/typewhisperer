"""Authenticated iPhone dashboard, restricted to the configured home network."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import threading
import time
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer

from studio import Handler
from passkeys import Passkeys

TLS = Path.home() / ".config/typewhisperer/tls"
HOST = "typewhisperer.local:8766"
COOKIE = "__Host-tw"
AGE = 30 * 86400


class Access:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.keys = Passkeys(HOST, path.with_name("passkey.bin"))
        self.code = None
        self.until = self.attempts = 0
        self.available = False

    def issue(self):
        with self.lock:
            self.code = f"{secrets.randbelow(10**10):010}"
            self.until = time.monotonic() + 300
            self.attempts = 5
            return {"code": self.code}

    def revoke(self):
        with self.lock:
            self.code = None
            self.keys.pending.clear()
            self.keys.path.unlink(missing_ok=True)
            self.path.unlink(missing_ok=True)
            return {"revoked": True}

    def login(self, value, remember=False):
        with self.lock:
            if not self.code or self.attempts <= 0 or time.monotonic() >= self.until:
                return None
            self.attempts -= 1
            if not isinstance(value, str) or not secrets.compare_digest(value.encode(), self.code.encode()):
                return None
            return self.start(remember)

    def start(self, remember):
        self.code = None
        self.keys.pending.clear()
        token = secrets.token_hex(32)
        self.save(token, remember)
        return token

    def save(self, token, remember):
        tmp = self.path.with_suffix(".tmp")
        digest = hashlib.sha256(token.encode()).hexdigest()
        tmp.write_text(("renew:" if remember else "") + digest)
        tmp.chmod(0o600)
        tmp.replace(self.path)

    def session(self, header):
        try:
            token = SimpleCookie(header)[COOKIE].value
            age = time.time()-self.path.stat().st_mtime
            saved = self.path.read_text()
            if age < AGE and secrets.compare_digest(saved.removeprefix("renew:"),
                                                    hashlib.sha256(token.encode()).hexdigest()):
                return token, saved.startswith("renew:"), age
        except (KeyError, ValueError, OSError):
            pass
        return None

    def authorized(self, header):
        with self.lock:
            return bool(self.session(header))


class Mobile(Handler):
    host = HOST
    origin = "https://" + HOST
    remote = True

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.reply({}, code=403)
        if self.path == "/" and not self.server.app.phone.authorized(self.headers.get("Cookie","")):
            return self.reply(Path(__file__).with_name("web").joinpath("login.html").read_bytes(),"text/html")
        super().do_GET()

    def cookie(self, token):
        self.session_cookie = f"{COOKIE}={token}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age={AGE}"

    def do_POST(self):
        if not self.allowed() or self.path.startswith("/api/phone/"):
            return self.reply({},code=403)
        access = self.server.app.phone
        data = None
        if self.path in ("/api/login", "/api/access", "/api/register/begin",
                         "/api/register/finish", "/api/passkey/begin", "/api/passkey/finish"):
            try:
                size = int(self.headers.get("Content-Length","0"))
                if not 0 < size <= 32768:
                    raise ValueError
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError
            except (ValueError, TypeError):
                return self.reply({},code=400)
        with access.lock:
            session = access.session(self.headers.get("Cookie",""))
            if data is not None:
                return self.sign_in(access, session, data)
            if not session:
                return self.reply({"message":"Sign in again."}, code=401)
            token, renew, age = session
            if renew and age >= 86400 and self.path == "/api/state":
                access.save(token, True)
                self.cookie(token)
        super().do_POST()

    def sign_in(self, access, session, data):
        remember = data.get("remember") is True
        if self.path == "/api/login":
            token = access.login(data.get("code"), remember)
            if not token:
                return self.reply({"message":"Invalid or expired code. Generate another on the Mac."}, code=401)
            self.cookie(token)
            return self.reply({"ok":True})
        if not session and not self.path.startswith("/api/passkey/"):
            return self.reply({}, code=401)
        if self.path == "/api/access":
            token, renew, _ = session
            if isinstance(data.get("remember"), bool):
                access.save(token, remember)
                self.cookie(token)
                renew = remember
            return self.reply({"remember":renew, "registered":access.keys.path.exists()})
        register = self.path.startswith("/api/register/")
        try:
            if self.path.endswith("/begin"):
                return self.reply(access.keys.begin(register))
            access.keys.finish(register, data)
            if not register:
                self.cookie(access.start(remember))
        except Exception:
            return self.reply({"message":"Passkey unavailable. Try again or use a Mac code."}, code=400)
        return self.reply({"ok":True})


class HomeServer(ThreadingHTTPServer):
    request_queue_size = 12

    def verify_request(self, request, client_address):
        return ipaddress.ip_address(client_address[0]) in self.network

    def process_request_thread(self, request, client_address):
        request.settimeout(8)
        try:
            with self.context.wrap_socket(request, server_side=True) as conn:
                self.finish_request(conn, client_address)
        except OSError:
            request.close()


def home_address():
    uuid = subprocess.check_output(["nmcli","-g","GENERAL.CON-UUID","device","show","wlan0"],
                                   timeout=3,text=True).strip()
    if not uuid or uuid != (TLS/"home.uuid").read_text().strip():
        return None
    info = json.loads(subprocess.check_output(["ip","-j","-4","address","show","dev","wlan0"],timeout=3))
    for entry in info[0]["addr_info"]:
        iface = ipaddress.IPv4Interface(f"{entry['local']}/{entry['prefixlen']}")
        if iface.ip.is_private and not iface.ip.is_link_local:
            return iface
    return None


def serve_phone(app):
    if not (TLS/"home.uuid").exists():
        return
    while True:
        try:
            iface = home_address()
            if iface:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(TLS/"server.pem", TLS/"server.key")
                with HomeServer((str(iface.ip),8766),Mobile) as server:
                    server.app, server.network, server.context = app, iface.network, ctx
                    server.timeout = .5
                    app.phone.available = True
                    while True:
                        deadline = time.monotonic()+5
                        while time.monotonic() < deadline:
                            server.handle_request()
                        if home_address()!=iface:
                            break
        except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError):
            pass
        finally:
            app.phone.available = False
        time.sleep(4)
