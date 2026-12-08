# Rotating the IPsec VPN certificate on a FortiGate (REST API)

How to replace the certificate an IPsec tunnel authenticates with, end to end,
using `openssl` + `curl` against the FortiOS REST API. Applies to FortiOS 8.0
(the CMDB/monitor API shape is stable across 6.4–8.0).

Runnable script: [`examples/rotate-ipsec-cert.sh`](../examples/rotate-ipsec-cert.sh).

---

## What you need

| Item | Notes |
|---|---|
| **X.509 certificate, PEM** | `vpn.crt`. RSA or EC. Self-signed (demo) or CA-signed (prod). |
| **Matching private key, PEM** | `vpn.key`, **unencrypted** (`-----BEGIN PRIVATE KEY-----`). |
| *(alternative)* | A single **PKCS#12** `.p12/.pfx` + its password instead of cert+key. |
| **REST API token** | From a `config system api-user` (see main README). |
| **Admin port** | e.g. `8443`. |

> **Key point:** certificates are **not** installed through the CMDB API —
> `/api/v2/cmdb/certificate/local` is **GET-only**. They are imported through the
> **monitor** API (`/api/v2/monitor/vpn-certificate/...`) with the file
> **base64-encoded**. The IPsec phase1 then references the cert by name.

---

## Step 1 — Create the certificate + key on Linux

```bash
# private key
openssl genrsa -out vpn.key 2048

# self-signed certificate (demo only)
openssl req -new -x509 -key vpn.key -out vpn.crt -days 365 \
  -subj "/C=MY/O=Demo/CN=vpn-cert-2026" \
  -addext "subjectAltName=DNS:vpn-cert-2026"

# --- production: generate a CSR and have your CA sign it, import the signed cert ---
# openssl req -new -key vpn.key -out vpn.csr -subj "/CN=vpn-cert-2026"
# openssl x509 -req -in vpn.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
#   -out vpn.crt -days 365 -sha256

# base64 encode as a SINGLE line (-w0) for the JSON body
CERT_B64=$(base64 -w0 vpn.crt)
KEY_B64=$(base64 -w0 vpn.key)
```

Sanity check the pair matches:
```bash
diff <(openssl x509 -in vpn.crt -noout -pubkey) <(openssl rsa -in vpn.key -pubout) && echo "key matches cert"
```

---

## Step 2 — Import the local certificate + key

```bash
FGT="10.0.0.5:8443"; TOKEN="PASTE_API_TOKEN"; VDOM="root"
BASE="https://$FGT/api/v2"

curl -sk -X POST "$BASE/monitor/vpn-certificate/local/import?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"type\":\"local\",\"certname\":\"vpn-cert-2026\",
       \"file_content\":\"$CERT_B64\",
       \"key_file_content\":\"$KEY_B64\",
       \"password\":\"\",\"key_password\":\"\"}"
```

Body fields: `type` (`local` for a cert+key), `certname` (name on the FortiGate),
`file_content` (base64 cert), `key_file_content` (base64 key), `password`
(cert-file password, empty for PEM), `key_password` (key password, empty if none).

### Step 2b — (optional) import the peer's CA for verification

```bash
CA_B64=$(base64 -w0 remote-ca.crt)
curl -sk -X POST "$BASE/monitor/vpn-certificate/ca/import?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"type\":\"ca\",\"certname\":\"REMOTE-CA\",\"file_content\":\"$CA_B64\"}"
```

---

## Step 3 — Point the IPsec phase1-interface at the new certificate

This is the actual "rotate" — a partial update (`PUT`) of the phase1 object.

```bash
curl -sk -X PUT "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"authmethod":"signature",
       "certificate":["vpn-cert-2026"],
       "peer":"REMOTE-CA",
       "peertype":"any",
       "localid":"vpn-cert-2026",
       "localid-type":"fqdn",
       "send-cert-chain":"enable"}'
```

| Field | Meaning |
|---|---|
| `authmethod` | `psk` or `signature`. Use `signature` for certificates. |
| `certificate` | **Array** of up to 4 local cert names (per the API schema). |
| `peer` / `peergrp` | Remote cert or CA name to verify the peer against. |
| `peertype` | `any` accepts the first matching cert; other values pin a specific peer ID. |
| `localid` / `localid-type` | Identity this FortiGate presents (`fqdn` or `asn1dn`). |
| `send-cert-chain` | `enable` to send the full chain (needed with intermediate CAs). |

The change takes effect on the next IKE renegotiation. To force it immediately,
bounce the tunnel (CLI): `diagnose vpn ike gateway flush` (or `execute vpn ipsec
tunnel down/up`), or wait for the SA lifetime.

---

## Step 4 — Verify

```bash
# which cert the phase1 now uses
curl -sk "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM&access_token=$TOKEN"

# local certificates installed on the box
curl -sk "$BASE/monitor/vpn-certificate/local?vdom=$VDOM&access_token=$TOKEN"

# IPsec tunnel / SA status
curl -sk "$BASE/monitor/vpn/ipsec"
```

---

## Step 5 — Retire the old certificate (after cutover)

```bash
curl -sk -X DELETE "$BASE/monitor/vpn-certificate/local/vpn-cert-OLD?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Zero-downtime rotation sequence

1. Import the **new** cert under a new name (Step 2).
2. Flip phase1 to the new name (Step 3) — do this on **both** ends if both authenticate by cert.
3. Confirm the tunnel renegotiates and passes traffic (`monitor/vpn/ipsec`).
4. **Then** delete the old cert (Step 5).

Keeping the old cert installed until step 3 means a rollback is just a second
phase1 `PUT` back to the old name.

---

## Notes & gotchas

- **Auth header:** with a Bearer token no CSRF header is needed. If you use
  **session login** instead, mutating calls (`POST`/`PUT`/`DELETE`) require
  `-H "X-CSRFTOKEN: <ccsrftoken cookie value>"`.
- **base64 must be single-line** — always `base64 -w0`, or the JSON body breaks.
- **Field-name check:** the monitor-import fields above follow the FortiOS API
  contract. Confirm against the exact build in one call:
  ```bash
  curl -k "$BASE/monitor/vpn-certificate/local/import?action=schema&access_token=$TOKEN"
  ```
- **TLS:** `-sk` disables verification for the self-signed admin GUI; never skip
  verification for production integration.
- **VDOM:** every call carries `?vdom=<name>` (`root` by default).
- **The CMDB path is read-only:** `GET /api/v2/cmdb/certificate/local` lists/reads
  certs; it cannot install them. Use the monitor import endpoints.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `-8102`/parse error on import | `file_content` not valid single-line base64, or missing `key_file_content` |
| Cert imported but tunnel still on old cert | phase1 `PUT` didn't apply — check `?vdom=` and the phase1 name |
| Phase1 rejects `authmethod` | value must be `psk` or `signature` (not `cert`) |
| Peer won't come up | peer's CA not imported / `peer` name wrong / `localid` mismatch |
| `403` on writes | session auth without `X-CSRFTOKEN`, or accprofile lacks `vpngrp` |
