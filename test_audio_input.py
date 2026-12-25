import struct
import unittest
from audio_input import mono16, I2S, YETI


class AudioInputTest(unittest.TestCase):
    def test_left(self):
        data = struct.pack("<iiii", -2147483648, 111111, 2147483647, -111111)
        self.assertEqual(mono16(data,I2S),struct.pack("<hh",-32768,32767))
        self.assertEqual(mono16(data,YETI),data)
