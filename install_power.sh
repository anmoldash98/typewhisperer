#!/bin/sh
set -eu
test "$(id -u)" = 0
case "${SUDO_USER:-}" in
    ''|root|*[!a-zA-Z0-9_-]*) echo "Run with sudo from the recorder account." >&2; exit 1 ;;
esac
dir=/etc/polkit-1/rules.d
file=$dir/49-typewhisperer-shutdown.rules
tmp=$(mktemp "$dir/.typewhisperer.XXXXXX")
trap 'rm -f "$tmp"' EXIT
cat > "$tmp" <<RULE
polkit.addRule(function(action, subject) {
    if (action.id === "org.freedesktop.login1.power-off" && subject.user === "${SUDO_USER}") {
        return polkit.Result.YES;
    }
});
RULE
chmod 644 "$tmp"
mv "$tmp" "$file"
echo "Normal power-off rule installed. The Pi will stay on."
