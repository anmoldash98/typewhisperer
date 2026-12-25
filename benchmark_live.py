"""On-device latency check. Uses only fixtures and simulated keyboard output."""
import sys
import time
import threading
from pathlib import Path
import numpy as np
import soundfile as sf
from dictate import decode, load_recognizer
from live import LiveTake, RATE
from live_typing import LiveTyping

def read(path):
    x, rate = sf.read(path, dtype="float32")
    if x.ndim == 2:
        x = x.mean(axis=1)
    if rate != RATE:
        x = np.interp(np.arange(0,len(x),rate/RATE),np.arange(len(x)),x).astype(np.float32)
    return x

def fixtures():
    root = Path("vocabulary-bench/tw-vocab-clips")
    for voice, gap in [("Samantha", .5), ("Daniel", .1)]:
        if root.exists():
            yield voice, np.concatenate([np.r_[read(root / f"{voice}-{name}.wav"), np.zeros(int(RATE*gap),np.float32)]
                                         for name in ("auth-0","off-0","mixed-0","other-0","auth-1","off-1")])
    yield "public", read("models/parakeet/en.wav")[:RATE*15]

def run(r, name, audio):
    cancel = threading.Event()
    previews, sent = [], []
    typed = ""
    def send(chunk):
        nonlocal typed
        from keyboard_hid import reports
        sent.append((time.monotonic()-start,chunk.text))
        if chunk.erase:
            typed = typed[:-chunk.erase]
        typed += chunk.text
        time.sleep(.017*(chunk.erase+len(reports(chunk.text))))
    out = LiveTyping(send,cancel,print,True)
    def preview(text, final):
        previews.append(time.monotonic()-start)
        if recording:
            out.update(text, final)
    take = LiveTake(lambda samples:decode(r,samples), preview, cancel)
    recording = True
    start = time.monotonic()
    for i in range(0,len(audio),400):
        part = audio[i:i+400]
        time.sleep(max(0,start+(i+len(part))/RATE-time.monotonic()))
        take.feed((part*32768).clip(-32768,32767).astype("<i2").tobytes())
    recording = False
    stop = time.monotonic()
    text, cost = take.finish(audio)
    decoded = time.monotonic()
    try:
        out.finish(text)
    except ValueError:
        print("DIVERGENCE",sent)
    print(name, "seconds %.2f preview %.2f first-key %.2f stop-decode %.2f stop-last-key %.2f compute %.2f match %s" %
          (stop-start,previews[0] if previews else -1,sent[0][0] if sent else -1,decoded-stop,time.monotonic()-stop,cost,
           typed==text), flush=True)
    print([(round(t,2),len(c)) for t,c in sent], text, flush=True)

if __name__=="__main__":
    recognizer=load_recognizer()
    for name,audio in fixtures():
        if len(sys.argv)==1 or name in sys.argv:
            run(recognizer,name,audio)
