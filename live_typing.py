"""Bluetooth output with optional recent-word correction, serialized separately from audio and decoding."""
import queue
import secrets
from keyboard_hid import LiveChunk, MAX_ERASE, reports
import re
from difflib import SequenceMatcher
import threading
from os.path import commonprefix

MAX_EDIT_WORDS = 8


def resume_offset(reference, boundary, text):
    """Map the last queued word into a revised draft, using unsent context too."""
    if text.startswith(boundary):
        return len(boundary)
    old = reference.split()
    spans = list(re.finditer(r"\S+", text))
    count = len(boundary.split())
    if not count or not spans:
        return None

    def key(word):
        return word.casefold().strip(".,?!:;“”\"") or word

    a = [key(w) for w in old]
    b = [key(m[0]) for m in spans]
    # Anchor the common beginning first so a repeated phrase farther into
    # the take cannot steal its alignment.
    same = 0
    while same < min(len(a), len(b)) and a[same] == b[same]:
        same += 1
    target = None
    if same >= count:
        target = count
    else:
        # Map both sides of edits. An insertion exactly at the boundary is
        # still unsent. Never interpolate across an ambiguous multiword edit.
        blocks = SequenceMatcher(None, a[same:], b[same:], autojunk=False).get_matching_blocks()
        for i, j, size in blocks:
            left, right = same+i, same+j
            if not size:
                break
            if left <= count <= left+size and (size >= 2 or same >= 2):
                target = right + count-left
                break
        if target is None and same >= 2 and count == same+1 and len(b) > same:
            # A single changed trailing word with a stable prefix.
            if not any(i == 0 and n for i, j, n in blocks):
                target = count
    if not target or target > len(spans):
        return None
    end = spans[target-1].end()
    # If punctuation just appeared at the cursor, it can still be typed.
    last = boundary.split()[-1]
    word = spans[target-1][0]
    if word.startswith(last) and word[len(last):].strip(".,?!:;") == "":
        end = spans[target-1].start() + len(last)
    return end


class LiveTyping:
    def __init__(self, send, cancel, report, autocorrect=False):
        self.take = secrets.token_hex(16) if autocorrect else None
        self.index = 0
        self.send = send
        self.cancel = cancel
        self.report = report
        self.previous = self.queued = ""
        self.reference = self.boundary = ""
        self.revised = False
        self.error = ""
        self.jobs = queue.SimpleQueue()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def enqueue(self, suffix, erase=0):
        if self.take:
            self.jobs.put(LiveChunk(self.take, self.index, erase, suffix))
            self.index += 1
        else:
            self.jobs.put(suffix)

    def correct(self, prefix):
        shared = commonprefix((self.queued, prefix))
        old = self.queued[len(shared):]
        if not old or len(old.split()) > MAX_EDIT_WORDS or not prefix:
            return False
        # Count actual HID characters, including punctuation expansions.
        erase = len(reports(old))
        if erase > MAX_ERASE:
            return False
        replacement = prefix[len(shared):]
        reports(replacement)
        self.enqueue(replacement, erase)
        self.queued = prefix
        return True

    def correct_recent_tail(self, text):
        """Leave older revisions alone when a unique phrase anchors a recent edit."""
        old = list(re.finditer(r"\S+", self.queued))
        if len(old) < 4:
            return False
        for i in range(max(3, len(old)-MAX_EDIT_WORDS), len(old)):
            # Require three exact words in both versions, with no repeated match.
            phrase = self.queued[old[i-3].start():old[i-1].end()]
            anchor = re.compile(r"(?<!\S)" + re.escape(phrase) + r"(?!\S)")
            matches = list(anchor.finditer(text))
            if len(matches) != 1 or len(anchor.findall(self.queued)) != 1:
                continue
            candidate = self.queued[:old[i-1].end()] + text[matches[0].end():]
            if candidate.startswith(self.queued):
                return False
            if self.correct(candidate):
                self.revised = self.queued != text
                return True
        return False

    def update(self, text, settled=False, *, final=False):
        if self.error or self.cancel.is_set():
            return
        # Only release complete words shared by two drafts. At a pause the
        # recognizer freezes that segment, including its punctuation.
        if settled:
            prefix = text
        else:
            shared = commonprefix((self.previous, text))
            prefix = shared.rpartition(" ")[0]
            # Keep one extra word provisional after typing begins. The latest
            # word can still change with context even across matching drafts.
            if self.queued and prefix.count(" ") >= 2:
                prefix = prefix.rpartition(" ")[0]
        self.previous = text
        if not prefix and not settled:
            return
        offset = resume_offset(self.reference, self.boundary, text)
        if (self.take and not text.startswith(self.queued)
                and (settled or (offset is not None and len(prefix) >= offset))
                and (self.correct(prefix) or (final and self.correct_recent_tail(prefix)))):
            self.reference, self.boundary = text, prefix
            self.revised = self.queued != prefix
            return True
        if offset is None:
            # A temporary rewrite can resolve on the next pass.
            return False
        if len(prefix) < offset:
            return
        suffix = prefix[offset:]
        if suffix:
            self.enqueue(suffix)
            self.queued += suffix
        self.reference, self.boundary = text, prefix
        self.revised = self.queued != prefix
        return True

    def _run(self):
        while (chunk := self.jobs.get()) is not None:
            if self.cancel.is_set():
                return
            try:
                self.send(chunk)
            except Exception as exc:
                # A partial send is ambiguous. Never resend or start a new request.
                self.error = str(exc) or "Bluetooth delivery interrupted."
                self.report(self.error)
                return

    def finish(self, text):
        aligned = self.update(text, settled=True, final=True)
        self.close()
        if self.error:
            raise RuntimeError(self.error)
        if aligned is False and not self.cancel.is_set():
            raise ValueError("Couldn’t locate the last typed word. Check the full transcript before continuing.")

    def close(self):
        self.jobs.put(None)
        self.thread.join()
