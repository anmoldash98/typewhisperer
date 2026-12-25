import threading
import unittest
import numpy as np
from live import LiveTake, RATE, pause_frames


def speech(seconds):
    return np.tile(np.array([.1, -.1], dtype=np.float32), int(seconds*RATE/2))


class TestLive(unittest.TestCase):
    def setUp(self):
        self.cancel = threading.Event()
        self.preview = []
        self.seen = threading.Event()
        self.audio = []
        def decode(audio):
            self.audio.append(audio)
            return ("first" if len(audio) >= RATE*5 else "tail", .2)
        def show(text, final):
            self.preview.append(text)
            self.seen.set()
        self.live = LiveTake(decode, show, self.cancel)
        self.addCleanup(self.live.close, True)

    def feed(self, samples):
        self.live.feed((samples*32768).astype('<i2').tobytes())

    def test_preview_is_not_committed(self):
        self.feed(speech(2))
        self.assertTrue(self.seen.wait(2))
        self.assertEqual(set(self.preview), {"tail"})
        self.assertEqual(self.live.finish(speech(5))[0], "first")

    def test_two_drafts_before_two_seconds(self):
        self.feed(speech(.8))
        self.assertTrue(self.seen.wait(2))
        self.seen.clear()
        self.feed(speech(.64))
        self.assertTrue(self.seen.wait(2))
        self.assertFalse(self.live.parts)

    def test_normal_hesitation_keeps_context(self):
        self.feed(np.r_[speech(2),np.zeros(RATE//2)])
        self.assertEqual(self.live.committed,0)

    def test_long_phrase_uses_shorter_natural_pause(self):
        self.feed(np.r_[speech(9),np.zeros(RATE//4)])
        self.assertGreater(self.live.committed, RATE*9)
        self.assertLess(pause_frames(600),pause_frames(300))

    def test_stop_uses_full_context_across_pause(self):
        samples = np.r_[speech(6),np.zeros(RATE//2),speech(1)]
        self.feed(samples)
        self.assertEqual(self.live.finish(samples)[0], "first")
        self.assertIs(self.audio[-1],samples)
        self.assertFalse(self.live.used_fallback)

    def test_full_pass_replaces_completed_phrase(self):
        samples = np.r_[speech(1),np.zeros(RATE),speech(1)]
        self.live.decode = lambda a: ("Take tomorrow off." if a is samples else "Take tomorrow auth.", .1)
        self.feed(samples)
        self.live.close()
        self.assertEqual(self.live.parts, ["Take tomorrow auth."])
        self.assertEqual(self.live.finish(samples)[0], "Take tomorrow off.")

    def test_full_decode_failure_recovers_tail(self):
        samples = np.r_[speech(6),np.zeros(RATE//2),speech(1)]
        self.feed(samples)
        self.live.close()
        def decode(audio):
            if audio is samples:
                raise RuntimeError("full decode failed")
            self.assertAlmostEqual(len(audio)/RATE,1.36)
            return "tail", .1
        self.live.decode=decode
        self.assertEqual(self.live.finish(samples)[0],"first tail")
        self.assertTrue(self.live.used_fallback)

    def test_cancel_during_final_pass(self):
        def decode(audio):
            self.cancel.set()
            return "discard", .1
        self.live.decode=decode
        self.assertEqual(self.live.finish(speech(1)),("",0.))

    def test_short_phrase_followed_by_silence(self):
        samples = np.r_[speech(1), np.zeros(RATE*2)]
        self.feed(samples)
        self.assertTrue(self.seen.wait(2))
        self.assertEqual(self.live.finish(samples)[0], "tail")
        self.assertIs(self.audio[-1], samples)

    def test_no_invented_tail(self):
        samples = np.r_[speech(6),np.zeros(RATE)]
        self.feed(samples)
        self.assertEqual(self.live.finish(samples)[0], "first")

    def test_cancel_during_decode(self):
        entered, release = threading.Event(), threading.Event()
        def decode(audio):
            entered.set()
            release.wait(2)
            return "ignored", .1
        self.live.decode = decode
        self.feed(speech(2))
        self.assertTrue(entered.wait(2))
        self.cancel.set()
        release.set()
        self.assertEqual(self.live.finish(speech(2))[0], "")
        self.assertFalse(self.preview)

    def test_failure_retries_whole_take(self):
        samples = np.r_[speech(6),np.zeros(RATE//2),speech(1)]
        def decode(audio):
            if len(audio)!=len(samples):
                raise RuntimeError
            return "recovered", .2
        self.live.decode = decode
        self.feed(samples)
        self.assertEqual(self.live.finish(samples)[0], "recovered")
