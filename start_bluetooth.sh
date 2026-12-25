#!/bin/sh
set -eu
cd "$HOME/typewhisperer"
python="$HOME/dictation-venv/bin/python"
if ! systemctl --user is-active --quiet typewhisperer-ble; then
    systemctl --user start typewhisperer-ble.service
    sleep 2
fi
if ! systemctl --user is-active --quiet typewhisperer-ble || ! test -S "$XDG_RUNTIME_DIR/typewhisperer.sock"; then
    echo "Keyboard service unavailable. Check Bluetooth on the Pi."
    exit 1
fi
echo "Bluetooth mode. Connect Type Whisper Keyboard in Mac Bluetooth settings if disconnected."
exec "$python" -u dictate.py --bluetooth
