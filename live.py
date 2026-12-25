"""Preview at natural pauses, then recognize the complete recording at Stop."""
import queue
import threading

RATE = 16000
FRAME = RATE // 50
FIRST = 40   # 800 ms
STEP = 32    # 640 ms minimum between drafts


def pause_frames(frames):
    # Preserve sentence context early. Prefer a shorter natural break over
    # repeatedly decoding an ever-growing uninterrupted recording.
    if frames < 275:
        return 42
    if frames < 350:
        return 14
    return 7


class LiveTake:
    def __init__(self, decode, preview, cancel):
        self.decode, self.preview, self.cancel = decode, preview, cancel
        self.jobs = queue.SimpleQueue()
        self.abort = threading.Event()
        self.parts = []
        self.elapsed = 0.
        self.failed = False
        self.committed = 0
        self.decoded_end = 0
        self.used_fallback = False
        self.pending = bytearray()
        self.frames = 0
        self.peak = 0.
        self.quiet = self.voiced = 0
        self.next_preview = FIRST
        self.worker = threading.Thread(target=self.run, daemon=True)
        self.worker.start()

    def feed(self, pcm):
        import numpy as np
        self.pending.extend(pcm)
        while len(self.pending) >= (self.frames+1)*FRAME*2:
            start = self.frames*FRAME*2
            frame = np.frombuffer(self.pending[start:start+FRAME*2], dtype="<i2")
            energy = float(frame.std())
            self.peak = max(energy, self.peak*.995)
            self.frames += 1
            if energy > max(1., self.peak*.09):
                self.voiced += 1
                self.quiet = 0
            else:
                self.quiet += 1
            pause = pause_frames(self.frames)
            if self.voiced >= 6 and self.quiet >= pause:
                # Divide only the silence, leaving context on both sides.
                size = (self.frames-min(8, pause//2))*FRAME*2
                self.jobs.put((bytes(self.pending[:size]), True))
                del self.pending[:size]
                self.committed += size//2
                self.frames = self.voiced = self.quiet = 0
                self.peak = 0.
                self.next_preview = FIRST
            elif self.frames >= self.next_preview and self.voiced >= 6 and self.quiet < 5:
                if self.jobs.empty():
                    self.jobs.put((bytes(self.pending[:start+FRAME*2]), False))
                    # Keep the decoder ahead of incoming audio as the window grows.
                    self.next_preview = self.frames + (STEP if self.frames < 70 else max(48, self.frames//3))

    def run(self):
        import numpy as np
        while (job := self.jobs.get()) is not None:
            if self.abort.is_set() or self.cancel.is_set():
                return
            pcm, final = job
            if not final and not self.jobs.empty():
                continue
            try:
                raw, elapsed = self.decode(np.frombuffer(pcm, dtype="<i2").astype(np.float32)/32768)
                self.elapsed += elapsed
                if final:
                    if not raw:
                        self.failed = True
                        return
                    self.parts.append(raw)
                    self.decoded_end += len(pcm)//2
                draft = " ".join(self.parts if final else [*self.parts, raw]).strip()
                if draft and not self.cancel.is_set() and not self.abort.is_set():
                    self.preview(draft, final)
            except Exception:
                self.failed = True
                return

    def close(self, discard=False):
        if discard:
            self.abort.set()
        self.jobs.put(None)
        self.worker.join()

    def finish(self, samples):
        # Drop queued drafts and join any in-flight native call. A single
        # recognizer must never decode the preview and final audio concurrently.
        self.close(discard=True)
        if self.cancel.is_set():
            return "", 0.
        try:
            raw, elapsed = self.decode(samples)
            self.elapsed += elapsed
            if not raw:
                raise ValueError("No speech recognized.")
        except (RuntimeError, ValueError, MemoryError):
            if self.cancel.is_set():
                return "", 0.
            if not self.parts:
                raise
            self.used_fallback = True
            raw = self._recover(samples)
        if self.cancel.is_set():
            return "", 0.
        return raw, self.elapsed

    def _recover(self, samples):
        # Only reuse phrases that actually finished decoding. A queued phrase
        # may have been skipped when Stop arrived.
        import numpy as np
        tail = samples[self.decoded_end:]
        parts = list(self.parts)
        if len(tail) and np.std(tail) >= .00001:
            if len(tail) < RATE//4:
                tail = np.pad(tail, (0, RATE//4-len(tail)))
            raw, elapsed = self.decode(tail)
            self.elapsed += elapsed
            if not raw:
                raise ValueError("Could not recover the end of this take.")
            parts.append(raw)
        return " ".join(parts)
