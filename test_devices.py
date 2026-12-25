import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess
import hardware
import devices
import phone


class TestDevice(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.peer = base / 'keyboard_peer'
        self.enterContext(patch.object(devices, "PEER", self.peer))
        self.run_command = self.enterContext(patch("devices.subprocess.run"))
        self.app = hardware.Appliance()
        self.app.mode = 'ready'
        self.access = self.app.phone = phone.Access(base / 'session')
        self.send = self.app.handle

    def test_passkey_one_use_and_revocation(self):
        keys = self.access.keys
        first = keys.begin(True)
        options = first["publicKey"]
        self.assertEqual(options["rp"]["id"], "typewhisperer.local")
        self.assertTrue(options["user"]["displayName"])
        self.assertEqual(options["authenticatorSelection"]["userVerification"], "required")
        with self.assertRaises(KeyError):
            keys.finish(True, first)
        self.assertNotIn(first["ticket"], keys.pending)
        keys.begin(True)
        keys.path.write_bytes(b"test")
        self.access.revoke()
        self.assertFalse(keys.path.exists())
        self.assertFalse(keys.pending)

    def test_remember_survives_restart_but_expires(self):
        token = self.access.login(self.access.issue()["code"], True)
        header = phone.COOKIE + "=" + token
        restored = phone.Access(self.access.path)
        self.assertTrue(restored.session(header)[1])
        with patch("phone.time.time", return_value=self.access.path.stat().st_mtime + phone.AGE):
            self.assertFalse(restored.authorized(header))

    def test_otp(self):
        code = self.access.issue()['code']
        self.assertFalse(self.access.login("invalid"))
        token = self.access.login(code)
        self.assertFalse(self.access.login(code))
        header = phone.COOKIE + "=" + token
        self.assertTrue(self.access.authorized(header))
        self.assertFalse(self.access.authorized(""))
        self.assertNotIn(token,self.access.path.read_text())
        self.access.revoke()
        self.assertFalse(self.access.authorized(header))

    def test_limits(self):
        code = self.access.issue()['code']
        for _ in range(5):
            self.access.login('invalid')
        self.assertFalse(self.access.login(code))
        code = self.access.issue()['code']
        self.access.until = 0
        self.assertFalse(self.access.login(code))

    def test_confirm(self):
        with self.assertRaises(ValueError):
            self.send("device/power",{})
        ticket = self.send("device/prepare",{})
        self.app.version += 1
        with self.assertRaises(ValueError):
            self.send("device/power",ticket)
        ticket = self.send("device/prepare",{})
        self.app.mode = "recording"
        with self.assertRaises(ValueError):
            self.send("device/power",ticket)
        self.run_command.assert_not_called()
        self.app.mode = 'ready'
        self.send("device/power",self.send("device/prepare",{}))
        self.run_command.assert_called_once_with(devices.LOGIN+["PowerOff","b","false"], timeout=5, check=True)
        self.assertEqual(self.app.mode,"shutting")

    def test_denied(self):
        self.run_command.side_effect = subprocess.CalledProcessError(1, "busctl")
        ticket = self.send("device/prepare",{})
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.send("device/power", ticket)
        self.run_command.assert_called_once()
        self.assertEqual(self.app.mode,"ready")

    @patch("devices.subprocess.check_output",return_value="Device AA:BB:CC:DD:EE:FF Work computer\n")
    def test_destination(self,_):
        old = self.app.controls.generation
        with self.assertRaises(ValueError):
            self.send("device/select",{"target":"unknown"})
        key = devices.PREFIX + "AA_BB_CC_DD_EE_FF"
        self.send("device/select",{"target":key})
        self.assertEqual(self.peer.read_text().strip(),key)
        with self.assertRaises(ValueError):
            self.send("type",{"text":"old","destination":old})

    @patch("devices.paired")
    def test_forget(self, paired):
        key = devices.PREFIX + "AA_BB_CC_DD_EE_FF"
        other = devices.PREFIX + "11_22_33_44_55_66"
        paired.return_value = {key:"Mac",other:"Phone"}
        self.send("device/select",{"target":key})
        with self.assertRaises(ValueError):
            self.send("device/forget",{"target":key,"confirm":other})
        self.run_command.assert_not_called()
        paired.side_effect = [paired.return_value,{other:"Phone"}]
        self.send("device/forget",{"target":key,"confirm":key})
        self.run_command.assert_called_once_with(["bluetoothctl","remove","AA:BB:CC:DD:EE:FF"],
            check=True,timeout=4,stdout=subprocess.DEVNULL)
        self.assertFalse(self.peer.read_text())
        self.assertFalse(self.app.controls.target)

class PhoneRoutes(unittest.TestCase):
    def test_access_boundary(self):
        from http.client import HTTPConnection
        from http.server import ThreadingHTTPServer
        import threading
        import json
        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1",0), phone.Mobile) as server:
            app = server.app = hardware.Appliance()
            access = app.phone = phone.Access(Path(tmp)/"test")
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                headers = {"Host":phone.HOST,"Origin":phone.Mobile.origin,"X-Typewhisperer":"1"}
                def post(action, data=None):
                    conn = HTTPConnection(*server.server_address,timeout=3)
                    conn.request("POST","/api/"+action,json.dumps(data or {}),headers)
                    res = conn.getresponse()
                    res.read()
                    conn.close()
                    return res
                self.assertEqual(post("state").status,401)
                self.assertEqual(post("register/begin").status,401)
                self.assertEqual(post("access",{"remember":True}).status,401)
                login = post("login",access.issue())
                self.assertEqual(login.status,200)
                cookie = login.getheader("Set-Cookie")
                for flag in ["Secure","HttpOnly","SameSite=Strict","Path=/"]:
                    self.assertIn(flag,cookie)
                headers["Cookie"]=cookie.split(";")[0]
                self.assertEqual(post("state").status,200)
                import os, time
                old = time.time()-2*86400
                os.utime(access.path,(old,old))
                self.assertIsNone(post("state").getheader("Set-Cookie"))
                self.assertEqual(post("access", {"remember":True}).status,200)
                os.utime(access.path,(old,old))
                self.assertIn("Max-Age=",post("state").getheader("Set-Cookie"))
                self.assertIsNone(post("state").getheader("Set-Cookie"))
                self.assertEqual(post("access", {"remember":False}).status,200)
                self.assertFalse(access.session(headers["Cookie"])[1])
                self.assertEqual(post("phone/issue").status,403)
                self.assertEqual(post("phone/revoke").status,403)
                headers["Origin"]="https://example.com"
                self.assertEqual(post("state").status,403)
                headers["Origin"]=phone.Mobile.origin
                access.revoke()
                self.assertEqual(post("state").status,401)
            finally:
                server.shutdown()
                thread.join()


class PairingRegistration(unittest.IsolatedAsyncioTestCase):
    async def test_default_agent_uses_registered_path(self):
        from unittest.mock import AsyncMock, Mock
        from types import SimpleNamespace
        import sys
        bus = Mock()
        bluez = SimpleNamespace(
            call=AsyncMock(return_value=[{}]), HCI="/org/bluez/hci0", BusType=Mock(),
            MessageBus=lambda **kw: SimpleNamespace(connect=AsyncMock(return_value=bus)),
            Variant=Mock(), ServiceInterface=type("Service", (), {"__init__": lambda self, name: None}),
            method=lambda: lambda fn: fn, DBusError=RuntimeError)
        pairing = devices.Pairing()
        pairing.stop = True
        with patch.dict(sys.modules, {"ble_keyboard": bluez}):
            await pairing.session()
        path = bus.export.call_args.args[0]
        bluez.call.assert_any_await(bus, "/org/bluez", "org.bluez.AgentManager1",
                                    "RegisterAgent", "os", [path,"NoInputNoOutput"])
        bluez.call.assert_any_await(bus, "/org/bluez", "org.bluez.AgentManager1",
                                    "RequestDefaultAgent", "o", [path])
        bus.disconnect.assert_called_once()
        agent = bus.export.call_args.args[1]
        with self.assertRaises(RuntimeError):
            agent.RequestAuthorization("/org/bluez/hci0/dev_A")
        pairing.stop = False
        agent.RequestAuthorization("/org/bluez/hci0/dev_A")
        with self.assertRaises(RuntimeError):
            agent.RequestAuthorization("/org/bluez/hci0/dev_B")
        self.assertFalse(hasattr(agent,"RequestPasskey"))
        self.assertFalse(hasattr(agent,"DisplayPasskey"))
