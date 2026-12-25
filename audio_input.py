"""Choose an ALSA input and convert INMP441 left-channel PCM to 16-bit mono."""
import os
from pathlib import Path

I2S = "plughw:CARD=sndrpigooglevoi,DEV=0"
YETI = "plughw:CARD=Microphone,DEV=0"
DEVICE = os.environ.get("TYPEWHISPERER_DEVICE", I2S if Path("/proc/asound/sndrpigooglevoi").exists() else YETI)
LABEL = {I2S: "INMP441", YETI: "Yeti USB"}.get(DEVICE, "ALSA")


def mono16(data, device):
    if device != I2S:
        return data
    # L/R is grounded. Take the high 16 bits of each little-endian left sample.
    pcm = bytearray(len(data) // 4)
    pcm[::2] = data[2::8]
    pcm[1::2] = data[3::8]
    return pcm
