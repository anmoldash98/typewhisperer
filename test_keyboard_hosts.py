import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import keyboard_hosts as h

MAC = h.ADAPTER + "/dev_AA_BB_CC_DD_EE_FF"
PHONE = h.ADAPTER + "/dev_11_22_33_44_55_66"
PRIVATE = h.ADAPTER + "/dev_FE_DC_BA_98_76_54"


def device(key, paired=True, connected=True):
    fields = dict(Address=key.split("dev_")[1].replace("_",":"),Paired=paired,Connected=connected)
    return {"org.bluez.Device1":{k:SimpleNamespace(value=v) for k,v in fields.items()}}


class HostTests(unittest.TestCase):
    def test_private_address(self):
        _, live = h.snapshot({PRIVATE:device(PHONE)})
        self.assertTrue(h.exclusive(live, PHONE))
        self.assertFalse(h.exclusive(live, PRIVATE))
        self.assertFalse(h.exclusive(live, MAC))

    def test_switch(self):
        paired,live = h.snapshot({MAC:device(MAC),PRIVATE:device(PHONE)})
        with TemporaryDirectory() as root:
            state = Path(root)/"hosts.txt"
            known = h.remember(MAC,paired,state)
            self.assertFalse(h.exclusive(live,MAC))
            self.assertEqual(h.previous_hosts(live,MAC,known),[])
            known = h.remember(PHONE,paired,state)
            self.assertEqual(h.previous_hosts(live,PHONE,known),[MAC])
            self.assertEqual(h.previous_hosts(live,MAC,known),[PRIVATE])
            self.assertFalse(h.exclusive(live,PHONE))
            self.assertFalse(h.previous_hosts(live,PHONE,h.remember(PHONE,{MAC},state)))

    def test_offline_target_and_unpaired(self):
        paired,live=h.snapshot({MAC:device(MAC),PRIVATE:device(PHONE,connected=False)})
        self.assertEqual(h.previous_hosts(live,PHONE,paired),[MAC])
        self.assertFalse(h.exclusive(live,PHONE))
        _,live=h.snapshot({PRIVATE:device(PHONE,paired=False)})
        self.assertFalse(h.exclusive(live,PHONE))
        self.assertEqual(h.previous_hosts(live,MAC,paired),[])

    def test_discovery(self):
        self.assertEqual(h.advertisement(False, set(), {}, ""), "off")
        self.assertEqual(h.advertisement(False, {MAC}, {}, MAC), "reconnect")
        self.assertEqual(h.advertisement(False, {MAC}, {PRIVATE:MAC}, MAC), "off")
        self.assertEqual(h.advertisement(True, {MAC}, {PRIVATE:MAC}, MAC), "pair")
        self.assertEqual(h.advertisement(True, set(), {}, ""), "pair")

    def test_readiness(self):
        self.assertIn("Select",h.waiting_reason("",set(),{}))
        self.assertIn("Connect",h.waiting_reason(PHONE,{PHONE},{MAC:MAC}))
        self.assertIn("Multiple",h.waiting_reason(PHONE,{PHONE,MAC},{PRIVATE:PHONE,MAC:MAC}))
        self.assertFalse(h.waiting_reason(PHONE,{PHONE},{PRIVATE:PHONE}))
