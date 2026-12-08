#!/usr/bin/env bash
# Generates a lab CA + one leaf certificate per FortiGate, used for X.509
# (signature) authentication of the branch<->hub IPsec tunnels.
# Output: certs/  (gitignored - contains private keys)
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)/certs"
mkdir -p "$D"
cd "$D"

if [ ! -f ca.key ]; then
  openssl genrsa -out ca.key 3072
  openssl req -x509 -new -nodes -key ca.key -sha256 -days 3650 \
    -subj "/CN=Lab-IPsec-CA" -out ca.crt
  echo "generated CA"
fi

for n in FGTVM-HUB-AA-1 FGTVM-HUB-AA-2 FGTVM-REMOTE-BRANCH; do
  [ -f "$n.crt" ] && continue
  openssl genrsa -out "$n.key" 2048
  openssl req -new -key "$n.key" -subj "/CN=$n" -out "$n.csr"
  openssl x509 -req -in "$n.csr" -CA ca.crt -CAkey ca.key -CAcreateserial -days 3650 -sha256 -out "$n.crt"
  rm -f "$n.csr"
  echo "generated $n"
done

echo "--- certs ---"
for f in ca.crt FGTVM-HUB-AA-1.crt FGTVM-HUB-AA-2.crt FGTVM-REMOTE-BRANCH.crt; do
  [ -f "$f" ] && openssl x509 -in "$f" -noout -subject -issuer 2>/dev/null | tr '\n' ' ' && echo
done
