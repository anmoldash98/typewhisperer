# 3D-printed case

A sloped, screwless case for the Typewhisperer reference build. It holds a Raspberry Pi 5, a 16-pixel LED ring, three key switches and an INMP441 microphone. All sizes are in millimeters.

![A finished build with the ring lit green](images/photo.jpg)

*Photos on this page show a finished build. Backgrounds were replaced and the photos were retouched.*

About 112 x 136 x 74 mm. The power button and trim ring stick out slightly.

## Parts that fit

| Part | Size this case was drawn for |
|---|---|
| Raspberry Pi 5 with the official Active Cooler | Standard board and mounting holes |
| INMP441 round microphone board | 14 mm across, sound hole in the center, a notch on two sides, header pins on the same side as the sound hole |
| WS2812B 16-pixel ring | 43.6 mm outside, 31.8 mm inside |
| 3 MX-style key switches and keycaps | 14 mm square cutout, 22 mm spacing |
| Female jumper wires | Plugs stay on the microphone |
| 4 stick-on rubber feet (optional) | Up to 10 mm |

Measure your microphone and ring before printing. Boards sold under the same name vary.

| Front | USB and Ethernet side |
|---|---|
| ![Front](images/photo-front.jpg) | ![USB and Ethernet side](images/photo-ports.jpg) |
| **Back: USB-C power, HDMI and vents** | **Base: microSD opening and air intake** |
| ![Back](images/photo-back.jpg) | ![Base](images/photo-base.jpg) |

## Print

Printed in PETG on a Bambu Lab P2S. Every file is already turned the right way, so don't auto-orient.

| Bambu Studio file | STL files | PETG | Supports |
|---|---|---|---|
| [`bambu/1-base.3mf`](bambu/1-base.3mf) | [`base`](stl/base.stl) | 41 g | Off |
| [`bambu/2-top.3mf`](bambu/2-top.3mf) | [`top`](stl/top.stl) and [`lettering`](stl/lettering.stl) | 104 g | **On**, tree, not limited to the build plate |
| [`bambu/3-small-parts.3mf`](bambu/3-small-parts.3mf) | [`ring-holder`](stl/ring-holder.stl), [`mic-clip`](stl/mic-clip.stl), [`power-button`](stl/power-button.stl) | 15 g | Off |

- The top prints upside down. The only place that needs support is the long USB and Ethernet opening.
- The lettering is a separate body for a second color. With STLs, load `top` and `lettering` together as one object with multiple parts. For a single color, assign both the same filament.
- Print the small parts first. They are quick and show whether your microphone and ring fit.

## Assemble

Shut down the Pi and unplug it before you touch any wiring. Signal assignments are in the [main README](../README.md#standalone-controls).

![Exploded view](images/exploded.png)

1. **Pi:** press it onto the four pegs on the base.
2. **Keys:** click the three switches into the top from the outside.
3. **LED ring:** pass its wires through the square holes in the ring holder and set the ring in the groove, LEDs up. Feed the wires into the case and press the holder in from the outside until the tabs catch.
4. **Microphone:** see the pictures below. The plugs point away from the round socket, with one row on each side of the red bar. Slide the board's "U1" edge under the lip, then press the opposite edge down until it clicks. Press on the board, not on the metal microphone.
5. **Mic clip:** push the round socket onto the peg under the ring holder. Turn the microphone **toward the keys** so its plugs clear the Pi's GPIO wires.
6. **Test:** connect everything and make a recording before closing the case.
7. **Close:** press the top onto the base until the bumps catch.
8. **Power button:** push it into the square hole on the right side, flat side down, until it clicks. It should not hold the Pi's own button down.

![Fitting the microphone](images/mic-clip.png)

![Inside the case](images/cutaway.png)

![Fitting the power button](images/power-button.png)

If the ring holder or the base feels loose, a few dabs of hot glue hold it. Keep glue away from the microphone's sound hole.

## Status

One case has been built from this design. The sloped groove in the ring holder was added afterwards to stop the print from sagging, and that version has not been printed yet. The push-in power button is fitted in the photos, but its length was estimated, so check that it presses and releases the Pi's button. Fits depend on your printer, so try the small parts first.

## Change the design

[`source/`](source) holds the editable Partdown CAD files. `main.asm.txt` puts the parts together. `rpi`, `mic`, `ledring` and `key` are simplified stand-ins for the electronics and are not meant to be printed.

The lettering uses outlines from Courier Prime and Caveat, both under the SIL Open Font License. The case files are covered by the repository's [license](../LICENSE).
