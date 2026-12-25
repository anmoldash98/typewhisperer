#!/bin/zsh
source "${0:A:h}/launcher.zsh"
echo 'Enter your Pi password to disable Bluetooth MIDI on the Pi and restart Bluetooth. Saved pairings stay.'
exec ssh -t -i "$PI_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o BatchMode=yes "${PI_USER}@typewhisperer.local" 'sudo /bin/sh ~/typewhisperer/bluetooth_midi.sh'
