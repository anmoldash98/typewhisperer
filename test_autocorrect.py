import unittest
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

import hardware
from keyboard_hid import BACKSPACE, OutputGuard, LiveChunk, encode_request, reports
from live_typing import LiveTyping


class TestAutocorrect(unittest.TestCase):
    def setUp(self):
        self.guard = OutputGuard()
        self.keys = []
        self.erased = 0
        self.out = LiveTyping(self.send, threading.Event(), self.fail, True)
        self.addCleanup(self.out.close)

    def send(self, chunk):
        keys, receipt = self.guard.prepare(encode_request(chunk)[:-1], "host")
        for key in keys:
            if key == BACKSPACE:
                self.erased += 1
                self.keys.pop()
            else:
                self.keys.append(key)
        self.guard.current = receipt

    def test_correct_and_continue(self):
        self.out.update("Check the off service.", True)
        self.out.update("Check the auth service. Then turn off the lights.", True)
        self.out.finish("Check the auth service. Then turn off the lights.")
        self.assertEqual(self.keys, reports("Check the auth service. Then turn off the lights."))
        self.assertEqual(self.erased, len("off service."))
        self.assertFalse(self.out.revised)

    def test_partial_draft_alone_cannot_delete(self):
        self.out.update("We can test this.",True)
        self.out.update("Something else")
        self.out.finish("We can test this.")
        self.assertEqual(self.erased,0)

    def test_exactly_eight_words_and_expansion(self):
        self.out.update("Keep this off—one two three four five six seven eight",True)
        self.out.finish("Keep this auth now.")
        self.assertEqual(self.keys,reports("Keep this auth now."))
        self.assertEqual(self.erased,len("off--one two three four five six seven eight"))

    def test_final_pass_can_fix_recent_word_despite_older_change(self):
        self.out.update("Monday we decided to spend the afternoon testing the off service.",True)
        self.out.finish("Tuesday we decided to spend the afternoon testing the auth service. Done.")
        self.assertEqual(self.keys,reports("Monday we decided to spend the afternoon testing the auth service. Done."))
        self.assertTrue(self.out.revised)
        self.assertEqual(self.erased,len("off service."))

    def test_nine_words_are_outside_window(self):
        self.out.update("Keep this off one two three four five six seven eight",True)
        self.out.finish("Keep this auth one two three four five six seven eight now.")
        self.assertTrue(self.out.revised)
        self.assertEqual(self.erased,0)
        self.assertEqual(self.keys,reports("Keep this off one two three four five six seven eight now."))

    def test_exact_erase_limit(self):
        self.out.update("Keep this off " + "a"*60,True)
        self.out.finish("Keep this auth now.")
        self.assertEqual(self.erased,64)
        self.assertEqual(self.keys,reports("Keep this auth now."))

    def test_service_rejects_65_backspaces(self):
        key = "c"*32
        self.send(LiveChunk(key,0,0,"a"*80))
        with self.assertRaises(ValueError):
            self.send(LiveChunk(key,1,65,"corrected"))

    def test_long_tail(self):
        self.out.update("Keep this off " + "a"*61,True)
        self.out.finish("Keep this auth " + "a"*61 + " next")
        self.assertEqual(self.erased,0)

    def test_disabled_and_plain_text(self):
        for text in ["\0"+"a"*32+":1:2:hi","\b", "\x1b"]:
            with self.assertRaises(ValueError):
                self.guard.prepare(encode_request(text)[:-1],"host")

    def test_invalid_edit_and_link_loss(self):
        key = "b"*32
        self.send(LiveChunk(key,0,0,"off"))
        for take,index,n,s,link in [(key,1,4,"auth","host"),(key,1,3,"auth","new"),
                                   (key,1,3,"🙂","host"),(key,2,3,"auth","host"),
                                   ("c"*32,1,3,"auth","host"),(key,0,1,"x","host")]:
            with self.assertRaises(ValueError):
                self.guard.prepare(encode_request(LiveChunk(take,index,n,s))[:-1], link)
        self.assertEqual(self.keys,reports("off"))

    def test_idle_persistence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hardware,"AUTOCORRECT",Path(tmp)/"setting"):
            app = hardware.Appliance()
            app.mode="ready"
            for setting in (True,False):
                self.assertEqual(app.handle("autocorrect",dict(enabled=setting))["liveAutocorrect"],setting)
                self.assertEqual(hardware.Appliance().autocorrect,setting)
            app.mode="recording"
            with self.assertRaises(ValueError):
                app.handle("autocorrect",dict(enabled=True))
