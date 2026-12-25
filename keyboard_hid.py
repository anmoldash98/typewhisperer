"""US keyboard HID reports. Printable text and bounded live corrections."""
import unicodedata
from dataclasses import dataclass

# Keyboard application, report 1, modifiers, reserved byte, six keys, five LEDs.
REPORT_MAP = bytes.fromhex("""
05 01 09 06 a1 01 85 01 05 07 19 e0 29 e7 15 00 25 01
75 01 95 08 81 02 95 01 75 08 81 01
95 05 75 01 05 08 19 01 29 05 91 02 95 01 75 03 91 01
95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 c0
""")
RELEASE = bytes(8)
KEYS = {}
for start, normal, shifted in [
    (4, "abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    (30, "1234567890", "!@#$%^&*()"),
    (44, " -=[]\\", " _+{}|"),
    (51, ";'`,./", ':"~<>?'),
]:
    for i, (base, upper) in enumerate(zip(normal, shifted, strict=True)):
        KEYS[base] = (0, start+i)
        if base != upper:
            KEYS[upper] = (2, start+i)


def reports(text):
    text = unicodedata.normalize("NFC", text).translate(str.maketrans({
        "’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "--",
        "…": "...", "\u00a0": " ", "\n": " ", "\t": " ", "\r": " ",
    }))
    if any(c not in KEYS for c in text):
        raise ValueError("Unsupported character for US keyboard. Nothing sent.")
    return [bytes((mod, 0, code, 0, 0, 0, 0, 0)) for mod, code in map(KEYS.get, text)]


# Live output uses a separate frame on the private Unix socket. Plain text
# cannot request editing keys. Each take has a fresh identifier.

MAX_ERASE = 64
BACKSPACE = bytes((0, 0, 42, 0, 0, 0, 0, 0))


@dataclass(frozen=True)
class LiveChunk:
    take: str
    index: int
    erase: int
    text: str


def encode_request(chunk):
    if isinstance(chunk, LiveChunk):
        header = f"\0{chunk.take}:{chunk.index}:{chunk.erase}:"
        text = chunk.text
    else:
        header, text = "", chunk
    if "\0" in text:
        raise ValueError("Invalid text.")
    return (header + text.replace("\n", " ")).encode() + b"\n"


class OutputGuard:
    """Count only acknowledged printable keys in one uninterrupted take."""
    def __init__(self):
        self.current = None

    def prepare(self, line, link):
        if not line.startswith(b"\0"):
            return reports(line.decode()), None
        take, index, erase, text = line[1:].decode().split(":", 3)
        index, erase = int(index), int(erase)
        if len(take) != 32 or not 0 <= erase <= MAX_ERASE or index < 0:
            raise ValueError("Invalid live edit.")
        count = 0
        if index:
            if not self.current or self.current[:3] != (link, take, index):
                raise ValueError("Keyboard connection changed. Check the transcript.")
            count = self.current[3]
        if erase > count:
            raise ValueError("Correction exceeds typed text.")
        keys = reports(text)  # Validate all replacement characters before erasing.
        if not keys and not erase:
            raise ValueError("Empty live request.")
        return [BACKSPACE]*erase + keys, (link, take, index+1, count-erase+len(keys))
