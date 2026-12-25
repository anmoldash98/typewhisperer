# Shared macOS launcher defaults. Keep device-specific settings out of Git.
PI_USER=pi
PI_UID=1000
PI_WIFI_MAC=''
PI_KEY="$HOME/.ssh/typewhisperer_pi"
config="${${(%):-%x}:A:h}/launcher.local"
if [[ -f "$config" ]]; then
  source "$config"
fi
