import io
import unittest
import wave
from unittest.mock import patch

from accuracy import History, TTL, distance, tokens
from studio import Studio


class AccuracyTest(unittest.TestCase):
    def setUp(self):
        self.app = Studio()
        self.app.mode = 'ready'
        self.h = self.app.history

    def add(self, text="Ask Clawed.", output="Ask Claude."):
        self.app.version += 1
        self.app.raw = text
        self.h.add(self.h.session, [0, .25, -.1], text, output, .4, 'Button', self.app.version)
        return next(reversed(self.h.items), None)

    def test_disabled_and_boundaries(self):
        self.assertIsNone(self.add())
        self.h.start(1)
        old = self.h.session
        self.h.stop()
        self.h.start(4)
        self.h.add(old, [], '', '', 0, '', 0)
        self.assertFalse(self.h.items)
        with patch('accuracy.time.monotonic',return_value=self.h.until+1):
            self.assertIsNone(self.add())
            self.assertFalse(self.h.session)

    def test_review(self):
        self.h.start(10)
        key = self.add()
        self.assertEqual(self.h.report()['words'], 0)
        data = self.app.handle('review/audio', {'id':key})
        with wave.open(io.BytesIO(data)) as audio:
            self.assertEqual((audio.getframerate(), audio.getnframes()), (16000,3))
        self.app.handle('review/save', {'id':key, 'reference':'Ask Claude.'})
        key2 = self.add('Data bricks','Data bricks')
        result = self.app.handle('review/save',{'id':key2,'reference':'Databricks'})
        self.assertEqual((result['rawErrors'],result['errors'],result['words']), (3,2,3))
        self.assertEqual(result['common'],[['data bricks','Databricks',1]])
        self.app.handle('review/reset',{'id':key2})
        self.assertEqual(self.h.report()['reviewed'],1)
        self.h.stop()
        self.assertEqual(len(self.h.items),2)
        self.app.handle('review/delete',{'id':key2})
        self.assertFalse(self.app.raw)
        self.app.handle('review/erase',{})
        self.assertFalse(self.h.items)
        self.assertFalse(self.h.used)

    def test_limits(self):
        self.h.start(1)
        with patch('accuracy.MAX_BYTES', 7):
            first=self.add()
            second=self.add()
        self.assertEqual(self.h.evicted,1)
        with self.assertRaises(ValueError):
            self.h.get(first)
        with patch('accuracy.time.monotonic',return_value=self.h.get(second).stamp+TTL+1):
            self.assertEqual(self.h.summary()['count'],0)
        self.assertEqual(self.h.used,0)

    def test_expiration_clears_latest_only_if_matching(self):
        self.h.start(10)
        self.add()
        with patch('accuracy.time.monotonic',return_value=self.h.until+TTL):
            self.app.expire_reviews()
        self.assertFalse(self.app.raw)
        self.h.start(1)
        self.add()
        self.app.version += 1
        self.app.raw = "Newer take"
        with patch('accuracy.time.monotonic',return_value=self.h.until+TTL):
            self.app.expire_reviews()
        self.assertEqual(self.app.raw,"Newer take")

    def test_scoring(self):
        self.assertEqual(distance(tokens("That's ME."),tokens("that’s me")),0)
        self.assertEqual(distance(tokens("x y z"),tokens("a y")),2)
        self.assertEqual(distance([],["a"]),1)
