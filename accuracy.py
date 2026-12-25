"""Volatile, opt-in review history. Call under Studio.lock."""
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
import io
import re
import secrets
import time
import wave

SAMPLE_RATE = 16000
TTL = 24 * 3600
MAX_BYTES = 256 * 1024 * 1024
MAX_TAKES = 500


def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold().replace("’", "").replace("'", ""))


def distance(a, b):
    """Word-level Levenshtein distance with insertions, deletions and replacements."""
    if a == b:
        return 0
    row = list(range(len(b) + 1))
    for i, word in enumerate(a, 1):
        prev, row = row, [i]
        for j, other in enumerate(b, 1):
            row.append(min(prev[j]+1, row[-1]+1, prev[j-1]+(word != other)))
    return row[-1]


def differences(source, reference):
    # Group adjacent changed words for suggestions. WER uses the exact distance above.
    def parts(line):
        return [word.strip('.,!?:;“”"()[]') for word in line.split() if tokens(word)]
    a, b = parts(source), parts(reference)
    match = SequenceMatcher(autojunk=False)
    match.set_seqs([tuple(tokens(x)) for x in a], [tuple(tokens(x)) for x in b])
    return [(" ".join(a[i:j]), " ".join(b[k:l]))
            for op, i, j, k, l in match.get_opcodes() if op != "equal"]


@dataclass
class Take:
    id: str
    created: float
    stamp: float
    raw: str
    output: str
    elapsed: float
    pcm: bytes
    source: str
    version: int
    review: dict | None = None

    def details(self):
        return dict(id=self.id, created=self.created, raw=self.raw, output=self.output,
                    seconds=len(self.pcm)/(2*SAMPLE_RATE), elapsed=self.elapsed,
                    source=self.source, review=self.review)

    def audio(self):
        stream = io.BytesIO()
        with wave.open(stream, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(SAMPLE_RATE)
            out.writeframes(self.pcm)
        return stream.getvalue()

    def score(self, reference):
        if not isinstance(reference, str) or len(reference) > 5000:
            raise ValueError("Use a transcript of up to 5,000 characters.")
        ref = tokens(reference)
        if not ref or len(ref) > 800:
            raise ValueError("Enter between 1 and 800 spoken words.")
        self.review = dict(reference=reference.strip(), words=len(ref),
                           rawErrors=distance(tokens(self.raw), ref),
                           errors=distance(tokens(self.output), ref),
                           changes=differences(self.output, reference))


class History:
    def __init__(self):
        self.items = {}
        self.until = self.used = self.evicted = self.revision = 0
        self.session = None
        self.warning = ""
        self.expired_version = None

    def prune(self):
        now = time.monotonic()
        if self.session and now >= self.until:
            self.stop()
        while self.items:
            item = next(iter(self.items.values()))
            if now - item.stamp < TTL:
                break
            self.expired_version = item.version
            self.delete(item.id)

    def summary(self):
        self.prune()
        return dict(active=bool(self.session), remaining=max(0, self.until-time.monotonic()),
                    count=len(self.items), revision=self.revision, used=self.used,
                    limit=MAX_BYTES, evicted=self.evicted, warning=self.warning)

    def start(self, hours):
        if hours not in (1, 4, 10) or type(hours) is not int:
            raise ValueError("Choose 1, 4 or 10 hours.")
        self.session = secrets.token_hex(12)
        self.until = time.monotonic()+hours*3600
        self.warning = ""
        self.revision += 1

    def stop(self):
        self.until = 0
        self.session = None
        self.revision += 1

    def add(self, session, samples, raw, output, elapsed, source, version):
        self.prune()
        if not session or session != self.session:
            return
        import numpy as np
        pcm = np.clip(np.asarray(samples)*32768, -32768, 32767).astype("<i2").tobytes()
        if not pcm or len(pcm) > MAX_BYTES:
            raise ValueError("Invalid clip size")
        while len(self.items) >= MAX_TAKES or self.used+len(pcm) > MAX_BYTES:
            self.delete(next(iter(self.items)))
            self.evicted += 1
        key = secrets.token_hex(12)
        self.items[key] = Take(key, time.time(), time.monotonic(), raw, output,
                               elapsed, pcm, source, version)
        self.used += len(pcm)
        self.revision += 1

    def get(self, key):
        self.prune()
        if not isinstance(key, str) or key not in self.items:
            raise ValueError("This recording has expired or been deleted.")
        return self.items[key]

    def delete(self, key):
        self.used -= len(self.items.pop(key).pcm)
        self.revision += 1

    def report(self):
        status = self.summary()
        clips = []
        words = raw_errors = errors = reviewed = 0
        mistakes = Counter()
        for take in reversed(self.items.values()):
            r = take.review
            if r:
                reviewed += 1
                words += r["words"]
                errors += r["errors"]
                raw_errors += r["rawErrors"]
                mistakes.update((a.casefold(), b) for a,b in r["changes"] if a and b)
            clips.append(dict(id=take.id, created=take.created, preview=take.output[:90],
                              seconds=len(take.pcm)/(2*SAMPLE_RATE),
                              errors=r["errors"] if r else None))
        return dict(status=status, clips=clips, words=words, reviewed=reviewed,
                    rawErrors=raw_errors, errors=errors,
                    common=[[a,b,n] for (a,b),n in mistakes.most_common(6)])
