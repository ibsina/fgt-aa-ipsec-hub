#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Demo: rotate the certificate used by an IPsec VPN on a FortiGate via REST API
# ---------------------------------------------------------------------------
# What you need on Linux:
#   * an X.509 certificate in PEM form  (vpn.crt)
#   * its matching PRIVATE KEY in PEM   (vpn.key, unencrypted)
#   (FortiGate also accepts a single PKCS#12 .p12/.pfx + password instead.)
#
# Key facts:
#   * Certificates are NOT installed through the CMDB API (/api/v2/cmdb/certificate/local
#     is read-only). They are IMPORTED through the monitor API, base64-encoded.
#   * The IPsec phase1-interface references certs by name and uses authmethod=signature.
#
# Usage: edit the variables, then run.  Needs: openssl, curl, base64.
# ---------------------------------------------------------------------------
set -euo pipefail

FGT="10.0.0.5:8443"          # FortiGate host:admin-port
TOKEN="PASTE_API_TOKEN"      # REST API token from an api-user
VDOM="root"
PHASE1="to-branch"           # IPsec phase1-interface name to rotate
NEWCERT="vpn-cert-$(date +%Y%m%d)"   # name for the new local certificate on the FGT
OLDERT="vpn-cert-OLD"        # existing cert to remove after cutover (optional)
PEER="fgt-peer"              # a `config user peer` object name on the FortiGate
                              # (NOT a cert name: the phase1 `peer` datasource is user.peer)

AUTH=(-H "Authorization: Bearer $TOKEN")
JSON=(-H "Content-Type: application/json")
BASE="https://$FGT/api/v2"

# --- 1. Create a certificate + key on Linux ---------------------------------
# MUST be a personal (leaf) cert: CA:FALSE + keyUsage. `openssl req -x509` on
# OpenSSL 3.x emits CA:TRUE with no keyUsage, which FortiOS then refuses to
# offer as an IPsec certificate ("entry not found in datasource" / PUT error -1).
# Demo = self-signed leaf. Production: same CSR, signed by your CA.
cat > leaf.ext <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth,clientAuth
subjectAltName=DNS:$NEWCERT
EOF
openssl genrsa -out vpn.key 2048
openssl req -new -key vpn.key -out vpn.csr -subj "/C=MY/O=Demo/CN=$NEWCERT"
openssl x509 -req -in vpn.csr -signkey vpn.key -out vpn.crt -days 365 -sha256 \
  -extfile leaf.ext

CERT_B64=$(base64 -w0 vpn.crt)
KEY_B64=$(base64 -w0 vpn.key)

# --- 2. Install the certificate + private key --------------------------------
# Method A (simplest): CMDB POST with plain PEM. `private-key` is mandatory
# (omit it -> -145 "The field private-key is empty!"); `range` is optional. The
# cert appears in the phase1 datasource immediately.
python3 - "$NEWCERT" <<'PY' | curl -sk -X POST "$BASE/cmdb/vpn.certificate/local?vdom=$VDOM" \
  "${AUTH[@]}" "${JSON[@]}" -d @-
import json, sys
print(json.dumps({"name": sys.argv[1], "range": "vdom",
                  "certificate": open("vpn.crt").read(),
                  "private-key": open("vpn.key").read()}))
PY

# Method B (Fortinet's documented file-upload path): monitor import, base64 of the
# FULL armored PEM for both files. type "regular" = GUI "Certificate" (cert file +
# key file); NOT "local" — that is cert-only and returns -396 if you send a key.
# curl -sk -X POST "$BASE/monitor/vpn-certificate/local/import?vdom=$VDOM" \
#   "${AUTH[@]}" "${JSON[@]}" \
#   -d "{\"type\":\"regular\",\"certname\":\"$NEWCERT\",\"scope\":\"vdom\",
#        \"file_content\":\"$CERT_B64\",
#        \"key_file_content\":\"$KEY_B64\",
#        \"password\":\"\"}"

# --- 2b. (optional) Import the peer's CA so its cert can be verified ---------
# CA_B64=$(base64 -w0 remote-ca.crt)
# curl -sk -X POST "$BASE/monitor/vpn-certificate/ca/import?vdom=$VDOM" \
#   "${AUTH[@]}" "${JSON[@]}" \
#   -d "{\"type\":\"ca\",\"certname\":\"$PEER\",\"file_content\":\"$CA_B64\"}"

# --- 3. Point the IPsec phase1-interface at the new certificate --------------
# Pre-flight: `set certificate ?` in `edit $PHASE1` must list $NEWCERT, and the
# `peer` object must already exist (`config user peer`), else this PUT returns
# HTTP 500 / error -1 with cli_error [] .
curl -sk -X PUT "$BASE/cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM" \
  "${AUTH[@]}" "${JSON[@]}" \
  -d "{\"authmethod\":\"signature\",
       \"certificate\":[\"$NEWCERT\"],
       \"peer\":\"$PEER\",
       \"peertype\":\"any\",
       \"localid\":\"$NEWCERT\",
       \"localid-type\":\"fqdn\",
       \"send-cert-chain\":\"enable\"}"

# --- 4. Verify ---------------------------------------------------------------
echo "--- phase1 authmethod + certificate ---"
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM" \
  | python3 -c 'import sys,json;r=json.load(sys.stdin)["results"];print(r["authmethod"], r["certificate"])'
echo "--- local certificates installed (CMDB; the monitor list 404s on 8.0.2) ---"
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.certificate/local?vdom=$VDOM" | head -c 500; echo
echo "--- ipsec tunnel status ---"
curl -sk "${AUTH[@]}" "$BASE/monitor/vpn/ipsec?vdom=$VDOM" | head -c 500; echo

# --- 5. After the new cert is in use, delete the old one ---------------------
# curl -sk -X DELETE "$BASE/cmdb/vpn.certificate/local/$OLDERT?vdom=$VDOM" "${AUTH[@]}"
