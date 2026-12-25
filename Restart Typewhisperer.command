#!/bin/zsh
source "${0:A:h}/launcher.zsh"
echo 'Enter your Pi password to reboot and check standalone startup.'
exec ssh -t -i "$PI_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=8 "${PI_USER}@typewhisperer.local" 'sudo systemctl reboot'
