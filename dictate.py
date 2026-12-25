"""Interactive dictation on the Pi, controlled by an SSH terminal."""
import argparse
import os
import select
import subprocess
import sys
from time import monotonic

import numpy as np

from audio_input import DEVICE, I2S, mono16
from corrections import clean_text
from speech import load_recognizer

RATE = 16000
LIMIT = 120



def command():
    line = sys.stdin.readline()
    return line.strip().lower() if line else "q"


def capture(device, control=sys.stdin, on_level=None, on_pcm=None):
    fmt, channels, width = ("S32_LE", "2", 8) if device == I2S else ("S16_LE", "1", 2)
    rest = b""
    args = ["arecord", "-q", "-D", device, "-t", "raw", "-f", fmt,
            "-c", channels, "-r", str(RATE), "--buffer-time=100000", "-d", str(LIMIT)]
    audio = bytearray()
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as recorder:
        try:
            while len(audio) < LIMIT * RATE * 2:
                ready, _, _ = select.select([control, recorder.stdout], [], [], 5)
                if not ready:
                    raise RuntimeError("Microphone stalled. Check the cable.")
                if control in ready:
                    key = command() if control is sys.stdin else os.read(control, 1).decode().strip()
                    if key == "q":
                        raise SystemExit
                    if key == "c":
                        return None
                    if not key:
                        break
                    print("Return to stop, c + Return to discard.")
                if recorder.stdout in ready:
                    part = os.read(recorder.stdout.fileno(), 8192)
                    if not part:
                        raise RuntimeError("Capture stopped unexpectedly. Check the microphone.")
                    part = rest + part
                    end = len(part) - len(part) % width
                    rest = part[end:]
                    if not end:
                        continue
                    part = mono16(part[:end], device)
                    if on_level:
                        on_level(float(np.max(np.abs(np.frombuffer(part, dtype="<i2").astype(np.float32)))) / 32768)
                    elif not audio:
                        print("● Recording    Return to stop    c + Return to discard", flush=True)
                    audio.extend(part)
                    if on_pcm:
                        on_pcm(part)
            else:
                print("Stopped at the two-minute limit.")
        finally:
            if recorder.poll() is None:
                recorder.terminate()
                try:
                    recorder.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    recorder.kill()
    return np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768


def decode(recognizer, samples):
    if len(samples) < RATE // 4:
        raise ValueError("Recording too short. Speak for at least a quarter second.")
    if np.std(samples) < .00001:
        raise ValueError("No signal. Check mute and gain.")
    samples = samples - samples.mean()
    samples *= min(100, .8 / max(.00001, np.max(np.abs(samples))))
    print("Transcribing on the Pi…", flush=True)
    start = monotonic()
    stream = recognizer.create_stream()
    stream.accept_waveform(RATE, samples)
    recognizer.decode_stream(stream)
    elapsed = monotonic() - start
    return stream.result.text.strip(), elapsed


def transcribe(recognizer, samples):
    try:
        raw, elapsed = decode(recognizer, samples)
    except ValueError as exc:
        print(exc)
        return
    text = clean_text(raw)
    duration = len(samples) / RATE
    print("\n" + (text or "[No speech recognized]"))
    print(f"\n{duration:.1f}s audio  ·  {elapsed:.2f}s decode  ·  RTF {elapsed/duration:.3f}")
    return text


def type_after_countdown(text):
    from keyboard_client import send_text

    print("Click the destination now. Return in this terminal cancels.")
    for seconds in range(5, 0, -1):
        print(f"Typing in {seconds}…", flush=True)
        if select.select([sys.stdin], [], [], 1)[0]:
            command()
            print("Canceled.")
            return
    try:
        send_text(text)
        print("Sent over Bluetooth.")
    except (RuntimeError, OSError) as error:
        print(f"Bluetooth error: {error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bluetooth", action="store_true")
    parser.add_argument("--device", default=DEVICE)
    args = parser.parse_args()
    print("Typewhisperer  /  Loading Parakeet on the Pi…", flush=True)
    recognizer = load_recognizer()
    print("Audio stays in memory. Text appears in this terminal. Two-minute limit per take.")
    last = None
    while True:
        if args.bluetooth and last:
            print("t + Return to type the last transcript after 5 seconds")
        print("\nReady    Return to start    q + Return to quit", flush=True)
        key = command()
        if key == "q":
            return
        if args.bluetooth and last and key == "t":
            type_after_countdown(last)
            continue
        if key:
            continue
        last = None
        try:
            samples = capture(args.device)
        except (OSError, RuntimeError) as error:
            print(error)
            continue
        if samples is None:
            print("Discarded.")
        else:
            last = transcribe(recognizer, samples)
            del samples


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
