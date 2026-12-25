import unittest
from keyboard_hid import reports, RELEASE

class KeyboardTest(unittest.TestCase):
    def test_printable(self):
        keys = reports(''.join(chr(i) for i in range(32, 127)))
        self.assertEqual(len(set(keys)), 95)
        self.assertTrue(all(len(k)==8 and k[0] in (0,2) and k[2] not in (40,43) for k in keys))
        self.assertNotIn(RELEASE, keys)

    def test_layout(self):
        self.assertEqual([k[2] for k in reports("z/")], [29, 56])
        self.assertEqual(reports("H")[0][:3], bytes([2,0,11]))

    def test_no_commands(self):
        self.assertEqual(reports("a\nb\t"), reports("a b "))
        self.assertEqual(reports("“Claude’s”"), reports("\"Claude's\""))
        with self.assertRaises(ValueError):
            reports("Hello 🌎")
