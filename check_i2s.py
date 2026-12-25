"""One in-memory INMP441 test, triggered by RECORD. No audio or text is logged."""
import re
import subprocess
import sys
from time import monotonic

import numpy as np
from speech import load_recognizer

recognizer = load_recognizer()
print("Waiting for RECORD (GPIO 17)", flush=True)
subprocess.run(["/usr/bin/python3", "-c",
    "from gpiozero import Button; b=Button(17,pull_up=True); "
    "b.wait_for_release(5); b.wait_for_press(180); raise SystemExit(0 if b.is_pressed else 1)"],
    check=True)
print("Capturing 10 seconds", flush=True)
raw = subprocess.check_output(["arecord","-q","-D","plughw:CARD=sndrpigooglevoi,DEV=0",
    "-c","2","-f","S32_LE","-r","16000","-d","10","-t","raw"],timeout=16)
frames = np.frombuffer(raw, dtype="<i4").reshape(-1,2).astype(np.float32)/2147483648.0
for i, name in enumerate(("left", "right")):
    samples = frames[:,i].copy()
    print(name,"mean",samples.mean(),"peak",abs(samples).max(),"std",samples.std(),
          "clip fraction",(abs(samples)>.999).mean(),flush=True)
    samples -= samples.mean()
    if samples.std() < .000001:
        continue
    samples *= min(100, .8 / max(.00001, abs(samples).max()))
    start = monotonic()
    stream = recognizer.create_stream()
    stream.accept_waveform(16000,samples)
    recognizer.decode_stream(stream)
    words = re.findall(r"\w+", stream.result.text.casefold())
    print(name, "decode",round(monotonic()-start,3),"words",len(words),
          "match","the quick brown fox jumps over the lazy dog" in " ".join(words),flush=True)
