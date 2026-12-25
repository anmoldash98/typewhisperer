"""Send printable text and bounded live corrections to the local Pi keyboard service."""
import os
import socket
from keyboard_hid import encode_request
from pathlib import Path


def send_text(text, cancel=None):
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / "typewhisperer.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        payload = encode_request(text)
        timeout = 2 if not text else 10 + len(payload) * .1
        connection.settimeout(timeout)
        connection.connect(str(path))
        if cancel is not None and cancel.is_set():
            return
        connection.sendall(payload)
        if cancel is not None:
            import select
            import time
            deadline = time.monotonic() + timeout
            while not select.select([connection], [], [], .02)[0]:
                if cancel.is_set():
                    return
                if time.monotonic() > deadline:
                    raise TimeoutError("Keyboard timed out")
        response = connection.makefile("rb").readline().decode().strip()
        if response != "OK":
            raise RuntimeError(response or "Keyboard disconnected")


if __name__ == "__main__":
    import sys
    send_text(sys.argv[1])
    print("Reports sent.")
