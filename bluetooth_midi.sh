#!/bin/sh
# Raspberry Pi OS BlueZ 5.82. Leave vendor configuration and other plugins intact.
set -eu
test "$(id -u)" = 0
dir=/etc/systemd/system/bluetooth.service.d
file=$dir/80-typewhisperer-no-midi.conf
config='[Service]
ExecStart=
ExecStart=/usr/libexec/bluetooth/bluetoothd --noplugin=midi'
if test -e "$file" && test "$(cat "$file")" != "$config"; then
  echo "Existing override differs. Leaving it intact."
  exit 1
fi
case "${1:-install}" in
  install)
    test "$(systemctl cat bluetooth | grep '^ExecStart=' | head -1)" = "ExecStart=/usr/libexec/bluetooth/bluetoothd"
    test -z "$(systemctl show -p DropInPaths --value bluetooth | sed "s|$file||g" | tr -d ' ')"
    mkdir -p "$dir"
    printf '%s\n' "$config" > "$file"
    ;;
  undo) test -f "$file" && rm "$file" ;;
  *) exit 2 ;;
esac
systemctl daemon-reload
if ! systemctl restart bluetooth || ! systemctl is-active --quiet bluetooth; then
  if test "${1:-install}" = install; then
    rm -f "$file"
    systemctl daemon-reload
    systemctl restart bluetooth
  fi
  exit 1
fi
echo 'Bluetooth service restarted. The keyboard will re-register automatically.'
