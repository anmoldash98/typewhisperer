import unittest

from corrections import clean_text


class CorrectionsTest(unittest.TestCase):
    def test_name(self):
        self.assertEqual(clean_text(" Clawed Code, clawed and CLAWED’s API. "),
                         "Claude Code, Claude and Claude’s API.")

    def test_boundaries(self):
        self.assertEqual(clean_text("ask Claude about declawed cats and claws."),
                         "Ask Claude about declawed cats and claws.")

    def test_blank(self):
        self.assertEqual(clean_text("  "), "")
