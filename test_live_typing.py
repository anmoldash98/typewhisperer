import threading
import unittest

from live_typing import LiveTyping


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.errors = []
        self.cancel = threading.Event()
        self.out = LiveTyping(self.sent.append, self.cancel, self.errors.append)
        self.addCleanup(self.out.close)

    def test_stable_words_and_punctuation(self):
        self.out.update("Turn off the authentic.")
        self.out.update("Turn off the auth service.")
        self.assertEqual(self.out.queued, "Turn off the")
        self.out.update("Turn off the auth service.", True)
        self.out.finish("Turn off the auth service. Turn off the lights.")
        self.assertEqual(self.sent, ["Turn off the", " auth service.", " Turn off the lights."])

    def test_recent_word_can_change(self):
        self.out.update("Please check the")
        self.out.update("Please check the off service.")
        self.out.update("Please check the off service.")
        self.assertEqual(self.out.queued, "Please check the")
        self.out.finish("Please check the auth service.")
        self.assertEqual("".join(self.sent), "Please check the auth service.")

    def test_resumes_before_stop_after_early_revision(self):
        self.out.update("Check the off flow and keep going", True)
        self.out.update("Check the auth flow and keep going with the new project")
        self.out.update("Check the auth flow and keep going with the new project today")
        self.assertTrue(self.out.queued.endswith(" with the"))
        self.out.finish("Check the auth flow and keep going with the new project today.")
        self.assertEqual("".join(self.sent),"Check the off flow and keep going with the new project today.")
        self.assertTrue(self.out.revised)

    def test_changes_before_cursor_do_not_repeat_words(self):
        self.out.update("We are testing the current design",True)
        self.out.update("We are now testing the current design and typing more",True)
        self.out.finish("We're testing the current design and typing more than once.")
        self.assertEqual("".join(self.sent),"We are testing the current design and typing more than once.")

    def test_punctuation_and_case(self):
        self.out.update("Hello there good morning",True)
        self.out.finish("Hello, there. Good morning! How are you?")
        self.assertEqual("".join(self.sent),"Hello there good morning! How are you?")

    def test_repeated_phrase(self):
        self.out.update("Please come back now",True)
        self.out.finish("Please, come back now and come back now.")
        self.assertEqual("".join(self.sent),"Please come back now and come back now.")

    def test_one_changed_word_at_edge(self):
        self.out.update("We can check off",True)
        self.out.finish("We can check auth in the browser.")
        self.assertEqual("".join(self.sent),"We can check off in the browser.")

    def test_final_divergence(self):
        self.out.update("We go home.")
        self.out.update("We go away.")
        with self.assertRaises(ValueError):
            self.out.finish("We went home.")
        self.assertEqual(self.sent, ["We go"])

    def test_no_replay_after_disconnect(self):
        def interrupted(chunk):
            self.sent.append(chunk)
            raise RuntimeError("Disconnected")
        self.out.send = interrupted
        self.out.update("First.", True)
        with self.assertRaises(RuntimeError):
            self.out.finish("First. Last.")
        self.assertEqual(self.sent, ["First."])
        self.assertEqual(self.errors, ["Disconnected"])

    def test_cancel_stops_pending_text(self):
        started = threading.Event()
        def send(chunk):
            self.sent.append(chunk)
            started.set()
            self.cancel.wait(2)
        self.out.send = send
        self.out.update("First.", True)
        self.assertTrue(started.wait(2))
        self.out.update("First. Second.", True)
        self.cancel.set()
        self.out.close()
        self.assertEqual(self.sent, ["First."])
