#!/bin/zsh
source "${0:A:h}/launcher.zsh"
exec ssh -t -i "$PI_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 "${PI_USER}@typewhisperer.local" 'exec ~/dictation-venv/bin/python -u ~/typewhisperer/dictate.py'
