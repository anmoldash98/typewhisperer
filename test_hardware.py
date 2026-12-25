import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import hardware


class ApplianceTest(unittest.TestCase):
    def setUp(self):
        self.app = hardware.Appliance()
        self.app.mode = "ready"
        self.app.autocorrect = False
        self.sent = []

        def capture(device, control, on_level, on_pcm=None):
            if os.read(control, 1) == b"c":
                return None
            return [0]*16000

        fake = SimpleNamespace(capture=capture, decode=lambda *_: ("test phrase", .1), RATE=16000)
        self.enterContext(patch.dict(sys.modules, {"dictate":fake}))
        self.enterContext(patch.object(hardware,"send_text",lambda text, cancel:self.sent.append(text)))
        self.enterContext(patch.object(hardware,"clean_text",lambda text:text.capitalize()))

    def wait(self,mode):
        for _ in range(200):
            if self.app.mode==mode:
                return
            time.sleep(.01)
        self.fail(self.app.mode)

    def test_single_unconfirmed_draft_is_not_typed_or_saved(self):
        import numpy as np
        def capture(device, control, on_level, on_pcm):
            pcm = np.tile(np.array([-500,500], dtype="<i2"), 8000)
            on_pcm(pcm.tobytes())
            return None if os.read(control, 1)==b"c" else pcm.astype(np.float32)/32768
        self.app.last = "older take"
        self.app.handle("review/start", {"hours":1})
        with patch.object(sys.modules["dictate"],"capture",capture):
            for key in (27,17):
                self.app.press(17)
                for _ in range(200):
                    if self.app.preview:
                        break
                    time.sleep(.01)
                self.assertEqual(self.app.state()["preview"],"Test phrase")
                self.assertEqual(self.app.last,"older take")
                self.assertFalse(self.sent)
                self.assertFalse(self.app.history.items)
                self.app.press(key)
                self.wait("ready")
                self.assertFalse(self.app.preview)
        self.assertEqual(self.sent, ["Test phrase"])
        self.assertEqual(len(self.app.history.items),1)

    def test_button_streams_once_web_does_not(self):
        import numpy as np
        def capture(device, control, on_level, on_pcm):
            pcm = np.r_[np.tile([-500,500],8000), np.zeros(16000)].astype("<i2")
            on_pcm(pcm.tobytes())
            return None if os.read(control,1)==b"c" else pcm.astype(np.float32)/32768
        with patch.object(sys.modules["dictate"],"capture",capture):
            for web, cancel in [(True,False),(False,True),(False,False)]:
                self.sent.clear()
                if web:
                    self.app.handle("record",{})
                else:
                    self.app.press(17)
                for _ in range(200):
                    if self.app.preview and (web or self.sent):
                        break
                    time.sleep(.01)
                self.assertEqual(self.app.mode,"recording")
                self.assertTrue(self.app.preview)
                self.assertEqual(self.sent,[] if web else ["Test phrase"])
                self.app.handle("discard" if cancel else "stop",{})
                self.wait("ready")
                self.assertEqual(self.sent,[] if web else ["Test phrase"])

    def test_revision_keeps_final_transcript_without_orange(self):
        import numpy as np
        def capture(device, control, on_level, on_pcm):
            on_pcm(np.tile(np.array([-500,500],dtype="<i2"),8000).tobytes())
            os.read(control,1)
            return np.zeros(16000)
        class Scenario:
            used_fallback = False
            def __init__(self, decode, preview, cancel):
                self.worker = SimpleNamespace(is_alive=lambda: False)
                self.preview = preview
            def feed(self, pcm):
                self.preview("I like the old design today",True)
            def finish(self, samples):
                return "I like the new design today and tomorrow.", .5
        with patch.object(hardware,"LiveTake",Scenario), patch.object(sys.modules["dictate"],"capture",capture):
            self.app.press(17)
            for _ in range(200):
                if self.sent:
                    break
                time.sleep(.01)
            self.app.press(17)
            self.wait("ready")
        self.assertEqual("".join(self.sent),"I like the old design today and tomorrow.")
        self.assertEqual(self.app.last,"I like the new design today and tomorrow.")
        self.assertEqual(self.app.flash,"done")
        self.assertFalse(self.app.error)
        self.assertTrue(self.app.state()["deliveryNote"])

    def test_changed_destination_stops_delivery(self):
        import threading
        started = threading.Event()
        original = sys.modules["dictate"].capture
        def capture(*args, **kwargs):
            started.set()
            return original(*args, **kwargs)
        with patch.object(sys.modules["dictate"],"capture",capture):
            self.app.press(17)
            self.assertTrue(started.wait(2))
            self.app.controls.generation = "different"
            self.app.press(17)
            self.wait("ready")
            self.assertFalse(self.sent)
            self.assertIn("destination changed",self.app.error)

    def test_physical(self):
        self.app.press(17)
        self.assertEqual(self.app.mode,"recording")
        self.app.press(17)
        self.wait("ready")
        self.assertEqual(self.sent,["Test phrase"])
        self.app.press(22)
        self.wait("ready")
        self.assertEqual(self.sent,["Test phrase"]*2)

    def test_cancel(self):
        for analyzing in (False, True):
            self.app.press(17)
            if analyzing:
                self.app.press(17)
            self.app.press(27)
            self.wait("ready")
            self.assertFalse(self.sent)

    def test_web(self):
        self.app.handle("record",{})
        self.app.handle("stop",{})
        self.wait("ready")
        self.assertEqual(self.app.raw,"test phrase")
        self.assertFalse(self.sent)

    def test_button_capture(self):
        self.app.handle("review/start", {"hours": 1})
        self.app.press(17)
        self.app.press(27)
        self.wait("ready")
        self.assertEqual(self.app.history.used, 0)
        self.app.press(17)
        self.app.press(17)
        self.wait("ready")
        item, = self.app.history.items.values()
        self.assertEqual((item.source,item.output,len(item.pcm)), ("Button","Test phrase",32000))
        self.app.press(22)
        self.wait("ready")
        self.assertEqual(len(self.app.history.items),1)
        self.app.handle("review/erase", {})
        self.assertFalse(self.app.last)
        self.assertFalse(self.app.history.session)

    def test_lights(self):
        for t in (0,.1,.5,1):
            r,g,b=hardware.color("transcribing",True,t)
            self.assertTrue(r and g and not b)
        self.assertEqual(hardware.color("ready",True,0),(0,3,0))


class RecoveryTest(unittest.TestCase):
    def test_waits_until_idle_and_only_retries_once(self):
        recovery = hardware.SubscriptionRecovery()
        self.assertFalse(recovery.due(0, True))
        self.assertFalse(recovery.due(14, True))
        self.assertFalse(recovery.due(16, False))
        self.assertTrue(recovery.due(18, True))
        self.assertFalse(recovery.due(100, True))
