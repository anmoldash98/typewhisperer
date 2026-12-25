#!/bin/zsh
source "${0:A:h}/launcher.zsh"
echo "Enter the Pi password to allow normal power-off. This does not shut down the Pi."
exec ssh -t -i "$PI_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o BatchMode=yes "${PI_USER}@typewhisperer.local" 'sudo /bin/sh ~/typewhisperer/install_power.sh'
