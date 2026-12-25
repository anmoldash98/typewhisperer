#!/bin/zsh
source "${0:A:h}/launcher.zsh"
echo 'Enter the Pi password to enable the I2S microphone and SPI and reboot the Pi.'
exec ssh -t -i "$PI_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=8 "${PI_USER}@typewhisperer.local" 'sudo /bin/sh ~/typewhisperer/enable_hardware.sh'
