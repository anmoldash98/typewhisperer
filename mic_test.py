"""Capture one short utterance in memory and benchmark offline recognition."""
import argparse
import re
import subprocess
from time import perf_counter

import numpy as np

from speech import load_recognizer

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("device", help="ALSA capture device such as plughw:CARD=Yeti,DEV=0")
parser.add_argument("--seconds", type=int, choices=range(1, 31), default=10)
parser.add_argument("--show-text", action="store_true", help="Print the transcript to this terminal")
parser.add_argument("--expect", help="Compare against a known phrase without printing the transcript")
args = parser.parse_args()
rate = 16000
recognizer = load_recognizer()
input("Ready. Press Enter to start recording.\n")
print(f"Recording for {args.seconds} seconds...", flush=True)
raw = subprocess.check_output([
    "arecord", "-q", "-D", args.device, "-t", "raw", "-f", "S16_LE",
    "-c", "1", "-r", str(rate), "-d", str(args.seconds),
], timeout=args.seconds + 8)
samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
if len(samples) != args.seconds * rate:
    raise SystemExit("Incomplete audio capture")
peak = float(np.abs(samples).max())
rms = float(np.sqrt(np.mean(samples**2)))
print(f"Peak {peak:.4f}, RMS {rms:.5f}, near clipping {np.mean(np.abs(samples) >= .999):.3%}")
if peak < .0001:
    raise SystemExit("No signal. Check mute and input gain.")
start = perf_counter()
stream = recognizer.create_stream()
stream.accept_waveform(rate, samples)
recognizer.decode_stream(stream)
elapsed = perf_counter() - start
text = stream.result.text.strip()
print(f"Decode {elapsed:.3f}s, RTF {elapsed/args.seconds:.3f}, {len(text.split())} words")
if args.expect:
    def words(value):
        return re.findall(r"\w+", value.casefold())
    expected = words(args.expect)
    actual = words(text)
    print("Expected phrase found:", bool(expected) and any(
        actual[i:i+len(expected)] == expected for i in range(len(actual))
    ))
if args.show_text:
    print(text)
