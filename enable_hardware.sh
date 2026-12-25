#!/bin/sh
# Run on the Pi via sudo. Keep a dated backup before adding the two overlays.
set -eu
file=/boot/firmware/config.txt
test -f /boot/firmware/overlays/googlevoicehat-soundcard.dtbo
test "$(id -u)" = 0
backup="$file.typewhisperer-$(date +%Y%m%d-%H%M%S)"
cp "$file" "$backup"
echo "Original configuration saved at $backup"
if ! grep -qxF '# Typewhisperer peripherals' "$file"; then
    printf '\n[all]\n# Typewhisperer peripherals\ndtoverlay=googlevoicehat-soundcard\ndtparam=spi=on\n' >> "$file"
fi
sync
tail -5 "$file"
echo 'Rebooting the Pi to load the microphone and SPI drivers.'
systemctl reboot
