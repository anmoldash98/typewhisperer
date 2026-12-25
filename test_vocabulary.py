import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import vocabulary as v
from studio import Studio


class VocabularyTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(v, "SETTINGS", root/"vocabulary.json"))
        self.base = v.read()

    def test_benchmarked_tokens(self):
        self.assertEqual(v.hints(self.base), "▁aut h :3")
        for term in ("Kubernetes", "OAuth", "Anthropic", "API gateway", "Claude Code"):
            self.assertEqual(v.encode(term).replace(" ", "").replace("▁", " ").strip(), term)

    def test_multiple(self):
        opts = v.validate(dict(enabled=True, strength="medium", words=["auth", "  API  gateway "]))
        self.assertEqual(opts["words"], ["auth", "API gateway"])
        self.assertEqual(v.hints(opts), "▁aut h :1.5/" + v.encode("API gateway") + " :1.5")
        self.assertIsNone(v.hints(dict(opts, enabled=False)))
        self.assertIsNone(v.hints(dict(opts, words=[])))

    def test_validation(self):
        for change in [dict(enabled=1),dict(strength="max"),dict(words="text"),
                       *[dict(words=words) for words in (["auth","AUTH"],[" "],["bad/entry"],
                       ["auth :100"],["one two three four five six seven"], ["x"*65], ["☃"],[None],
                       [str(i)+"a" for i in range(101)])]]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                v.save(dict(self.base, **change))
        self.assertFalse(v.SETTINGS.exists())

    def test_save_only_when_idle(self):
        app = Studio()
        app.recognizer = Mock()
        app.raw = "Turn off the lights."
        new = dict(self.base,words=["auth","OAuth"])
        data = dict(before=self.base, settings=new)
        app.mode="recording"
        with self.assertRaises(ValueError):
            app.handle("vocabulary", data)
        app.mode="ready"
        state=app.handle("vocabulary",data)
        self.assertEqual(state["vocabulary"],new)
        self.assertEqual(state["raw"],app.raw)
        self.assertEqual(Studio().vocabulary,new)
        with self.assertRaises(ValueError):
            app.handle("vocabulary", data)

    def test_failed_save_preserves_active_settings(self):
        app=Studio()
        app.mode="ready"
        old=app.recognizer=Mock()
        with patch.object(v, "save", side_effect=OSError("write failed")),self.assertRaises(OSError):
            app.handle("vocabulary",dict(before=self.base,settings=dict(self.base,enabled=False)))
        self.assertIs(app.recognizer,old)
        self.assertEqual(app.vocabulary,self.base)
