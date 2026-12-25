import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Keep NumPy loaded across mocked recorder modules.
import numpy

import corrections
import hardware
from studio import Studio


class FillerTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(corrections, "FILLER_SETTING", root/"flag"))
        self.enterContext(patch.object(corrections, "DICTIONARY", root/"dictionary.json"))

    def test_cleanup(self):
        for raw, expected in [
            ("Um, ask, uh, Clawed.", "Ask Claude."),
            ("Well, um, uh, I like it.", "Well I like it."),
            ("umm, uhh... so, like, you know?", "So, like, you know?"),
            ("I um... think so.", "I think so."),
            ("Open um.com and uh.org.", "Open um.com and uh.org."),
            ("First. Uh, next.", "First. Next."),
            ("We should um go, uh.", "We should go."),
            ("Um, uh!", ""),
            ("um, I like this.", "I like this."),
            ("Uh-oh, uh-huh, a number, a drum and an umbrella.", "Uh-oh, uh-huh, a number, a drum and an umbrella."),
            ('Say “um” or "uh", then 10 um and um_value.', 'Say “um” or "uh", then 10 um and um_value.'),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(corrections.clean_text(raw,remove_fillers=True),expected)

    def test_persist_and_preview(self):
        app = Studio()
        app.mode="ready"
        app.raw="Um, use Clawed."
        self.assertEqual(app.state()["text"], "Um, use Claude.")
        state=app.handle("fillers",{"enabled":True})
        self.assertEqual(state["text"],"Use Claude.")
        self.assertEqual(state["raw"],app.raw)
        self.assertTrue(Studio().remove_fillers)
        with self.assertRaises(ValueError):
            app.handle("fillers",{"enabled":"false"})
        self.assertTrue(corrections.read_fillers())
        app.mode="recording"
        with self.assertRaises(ValueError):
            app.handle("fillers",{"enabled":False})
        app.mode="ready"
        self.assertFalse(app.handle("fillers",{"enabled":False})["removeFillers"])
        self.assertFalse(Studio().remove_fillers)

    def test_physical_and_review(self):
        corrections.save_fillers(True)
        app=hardware.Appliance()
        app.autocorrect=False
        app.mode="ready"
        app.handle("review/start",{"hours":1})
        results=iter(["Um, ask Clawed.", "Uh, um."])
        fake=SimpleNamespace(capture=lambda dev,fd,cb,on_pcm=None:[0]*16000 if os.read(fd,1) else None,
                             decode=lambda *_:(next(results),.1), RATE=16000)
        self.enterContext(patch.dict(sys.modules, {"dictate":fake}))
        sent=[]
        self.enterContext(patch.object(hardware,"send_text",lambda text,cancel:sent.append(text)))
        def wait():
            for _ in range(200):
                if app.mode=="ready":
                    return
                time.sleep(.01)
            self.fail(app.mode)
        for _ in range(2):
            app.press(17)
            app.press(17)
            wait()
            app.press(22)
            wait()
        self.assertEqual(sent,["Ask Claude."]*2)
        self.assertFalse(app.last)
        self.assertEqual([(i.raw,i.output) for i in app.history.items.values()],
                         [("Um, ask Clawed.","Ask Claude."),("Uh, um.","")])
