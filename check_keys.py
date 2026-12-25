"""Watch the three active-low buttons without sending any keystrokes."""
from gpiozero import Button
from time import monotonic, sleep

pins = (17, 27, 22)
buttons = [Button(pin, pull_up=True, bounce_time=0.04) for pin in pins]
try:
    sleep(.15)
    start = monotonic()
    last = None
    while monotonic() - start < 150:
        down = [p for p,b in zip(pins,buttons) if b.is_pressed]
        if down != last:
            print(f"{monotonic()-start:.2f}s", down or "released", flush=True)
            last = down
        sleep(.015)
finally:
    for button in buttons:
        button.close()
