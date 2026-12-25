#!/bin/sh
set -eu
cd "$HOME/typewhisperer"
systemctl --user start typewhisperer-ble.service typewhisperer.service
echo "Connected to the standalone recorder. Closing this window ends web access only."
exec sleep infinity
