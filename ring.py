"""WS2812B ring on SPI0 MOSI, 16 pixels. RGB inputs capped at 12/255."""
from time import sleep

def frame(r, g, b):
    bits = ''.join('110' if byte & (1 << i) else '100'
                   for byte in (g, r, b) for i in range(7, -1, -1))
    return int(bits, 2).to_bytes(9, 'big')


class Ring:
    def __init__(self):
        import spidev
        self.spi = spidev.SpiDev()
        self.spi.open(0, 0)
        self.spi.mode = 0
        self.spi.max_speed_hz = 2400000

    def show(self, r=0, g=0, b=0):
        pixel = frame(*(min(12, max(0, int(c))) for c in (r,g,b)))
        reset = bytes(100)
        self.spi.xfer2(list(reset + pixel * 16 + reset))

    def close(self):
        self.show()
        self.spi.close()


if __name__ == '__main__':
    ring = Ring()
    try:
        for _ in range(2):
            for rgb in ((12,0,0), (0,12,0), (0,0,12)):
                print(rgb, flush=True)
                ring.show(*rgb)
                sleep(1.5)
    finally:
        ring.close()
