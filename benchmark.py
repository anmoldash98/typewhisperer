"""Time local inference with the bundled sample or a mono WAV."""
import argparse
from pathlib import Path
from time import perf_counter

import soundfile as sf

from speech import load_recognizer, model

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("wav", type=Path, nargs="?", default=model / "en.wav")
parser.add_argument("--threads", type=int, default=4)
args = parser.parse_args()
samples, rate = sf.read(args.wav, dtype="float32")
if samples.ndim != 1 or not len(samples):
    parser.error("Expected nonempty mono audio")
duration = len(samples) / rate
start = perf_counter()
recognizer = load_recognizer(args.threads)
method = "vocabulary" if recognizer.hints else "greedy"
print(f"Model load {perf_counter()-start:.2f}s, audio {duration:.2f}s", flush=True)
for run in ("First", "Warm"):
    start = perf_counter()
    stream = recognizer.create_stream()
    stream.accept_waveform(rate, samples)
    recognizer.decode_stream(stream)
    elapsed = perf_counter() - start
    print(f"{run} {method} decode {elapsed:.3f}s, RTF {elapsed/duration:.3f}", flush=True)
    if args.wav == model / "en.wav":
        print(stream.result.text)
    else:
        print(f"Transcript length {len(stream.result.text)} characters")
