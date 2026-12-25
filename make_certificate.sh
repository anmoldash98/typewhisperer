#!/bin/sh
# Issue one local TLS certificate. Only the server key survives issuance.
set -eu
umask 077
base="$HOME/.config/typewhisperer"
mkdir -p "$base"
test ! -e "$base/tls"
temp=$(mktemp -d "$XDG_RUNTIME_DIR/tw-issuer.XXXXXXXX")
trap 'rm -f "$temp/ca.key" "$temp/leaf.csr" "$temp/extensions"; rmdir "$temp"' EXIT
cd "$base"
mkdir tls.new
cd tls.new
nmcli -g GENERAL.CON-UUID device show wlan0 > home.uuid
grep -Eq '^[0-9a-f-]{36}$' home.uuid
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -noenc -days 400 -sha256 \
 -subj '/CN=Typewhisperer Home Root' -keyout "$temp/ca.key" -out root.pem \
 -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' -addext 'keyUsage=critical,keyCertSign,cRLSign' \
 -addext 'nameConstraints=critical,permitted;DNS:typewhisperer.local'
openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -noenc -keyout server.key \
 -subj '/CN=typewhisperer.local' -out "$temp/leaf.csr"
cat > "$temp/extensions" <<'EXT'
basicConstraints=critical,CA:FALSE
subjectAltName=DNS:typewhisperer.local
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
EXT
openssl x509 -req -in "$temp/leaf.csr" -CA root.pem -CAkey "$temp/ca.key" -set_serial "0x$(openssl rand -hex 16)" \
 -days 365 -sha256 -extfile "$temp/extensions" -out server.pem
openssl verify -CAfile root.pem -purpose sslserver -verify_hostname typewhisperer.local server.pem
openssl x509 -in root.pem -outform der -out Typewhisperer.cer
openssl x509 -in root.pem -noout -fingerprint -sha256
cd ..
mv tls.new tls
