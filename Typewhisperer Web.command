#!/bin/zsh
source "${0:A:h}/launcher.zsh"
set -eu
url=http://127.0.0.1:8765
page="${1:-dictation}"
if curl -fs --max-time 1 "$url/" | grep -q '<title>Typewhisperer</title>'; then
  open "$url/#$page"
  exit 0
fi
echo "Starting Typewhisperer. Keep this window open. Press Control-C to disconnect."
# Bonjour can stay unavailable after a VPN disconnect. Use the Pi's
# Wi-Fi entry if present, always verifying its pinned .local SSH key.
hosts=(typewhisperer.local)
address=$(arp -an | awk -v mac="$PI_WIFI_MAC" 'mac != "" && tolower($4) == tolower(mac) {gsub(/[()]/,"",$2); print $2; exit}')
if [[ "$address" == <->.<->.<->.<-> ]]; then
  hosts=("$address" "${hosts[@]}")
fi
pid=""
trap 'if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; fi' EXIT
trap 'exit 0' INT TERM HUP
for destination in "${hosts[@]}"; do
  ssh -tt -n -i "$PI_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -L "127.0.0.1:8765:/run/user/${PI_UID}/typewhisperer-web.sock" -o HostKeyAlias=typewhisperer.local "${PI_USER}@$destination" 'cd ~/typewhisperer && ./start_web.sh' &
  pid=$!
  for attempt in {1..40}; do
    kill -0 "$pid" 2>/dev/null || break
    if curl -fs --max-time 1 "$url/" | grep -q '<title>Typewhisperer</title>'; then
      open "$url/#$page"
      wait "$pid" || true
      pid=""
      exit
    fi
    sleep .5
  done
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
  pid=""
done
echo "Could not reach the Pi. Check home Wi-Fi and whether your VPN permits local connections."
exit 1
