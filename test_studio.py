import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import corrections
from studio import Studio


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dictionary = patch.object(corrections, "DICTIONARY", Path(tmp.name) / "dictionary.json")
        dictionary.start()
        self.addCleanup(dictionary.stop)
        self.app = Studio()
        self.app.mode = "ready"
        self.app.raw = "ask Clawed about data bricks."

    def change(self, rules):
        return self.app.handle("rules", {"before": corrections.read_rules(), "rules": rules})

    def test_shared_dictionary(self):
        rules = corrections.read_rules() + [["data bricks", "Databricks"]]
        self.assertEqual(self.change(rules)["text"], "Ask Claude about Databricks.")
        self.assertEqual(corrections.clean_text("Data bricks"), "Databricks")
        self.assertEqual(self.change([])["text"], "Ask Clawed about data bricks.")
        self.assertEqual(corrections.read_rules(), [])

    def test_conflicts(self):
        for rules in [[["abc","one"],["ABC","two"]], [["","empty"]], [["bad"]]]:
            with self.assertRaises(ValueError):
                self.change(rules)
        with self.assertRaises(ValueError):
            self.app.handle("rules", {"before": [], "rules": []})
        self.assertEqual(corrections.read_rules(), corrections.DEFAULT)

    def test_literal(self):
        self.change([["C++", "C plus plus"], ["plus plus", r"\1"]])
        self.assertEqual(corrections.clean_text("Use C++!"), r"Use C \1!")

    def test_busy_and_clear(self):
        self.app.mode = "recording"
        for action in ["record", "type", "clear"]:
            with self.assertRaises(ValueError):
                self.app.handle(action, {})
        self.app.mode = "ready"
        self.assertEqual(self.app.handle("clear", {})["raw"], "")
