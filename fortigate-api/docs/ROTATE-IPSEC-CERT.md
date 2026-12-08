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

> **Key point:** a cert+key can be installed either way — a **CMDB `POST`
> `/api/v2/cmdb/vpn.certificate/local`** with plain PEM strings (simplest), or the
> **monitor** API `/api/v2/monitor/vpn-certificate/local/import` with the files
> **base64-encoded**. (The `certificate.*` namespace, `/api/v2/cmdb/certificate/local`, is
> GET-only — that is a different table from `vpn.certificate.local`.) Either way the IPsec
> phase1 references the cert by name, and the cert must be a **leaf** to be selectable.

---

## Step 1 — Create the certificate + key on Linux

The certificate must be a **personal (leaf) certificate**: `basicConstraints=CA:FALSE` plus
`keyUsage`/`extendedKeyUsage`. FortiOS silently refuses to offer anything else as an IPsec
`certificate` (import still returns 200 — see the trap below).

```bash
# private key
openssl genrsa -out vpn.key 2048

# extensions for a LEAF cert used for IKE
cat > leaf.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth,clientAuth
subjectAltName=DNS:vpn-cert-2026
EOF

# self-signed LEAF certificate (demo only)
openssl req -new -key vpn.key -out vpn.csr -subj "/C=MY/O=Demo/CN=vpn-cert-2026"
openssl x509 -req -in vpn.csr -signkey vpn.key -out vpn.crt -days 365 -sha256 -extfile leaf.ext

# --- production: same CSR, signed by your CA instead ---
# openssl x509 -req -in vpn.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
#   -out vpn.crt -days 365 -sha256 -extfile leaf.ext

# base64 encode as a SINGLE line (-w0) for the JSON body
CERT_B64=$(base64 -w0 vpn.crt)
KEY_B64=$(base64 -w0 vpn.key)
```

> **Trap: `openssl req -new -x509 ...` produces a CA certificate.** On OpenSSL 3.x that one-shot
> form defaults to `basicConstraints=critical,CA:TRUE` with no `keyUsage` at all. The import
> succeeds (`status: success`) and `execute vpn certificate local verify` says the key matches,
> but the cert is **not selectable** as an IPsec certificate — `set certificate <name>` answers
> `entry not found in datasource`, and the phase1 `PUT` over the API fails with
> **`error: -1`, HTTP 500**. Always build the leaf with an explicit `-extfile` (as above) or
> pass `-addext basicConstraints=critical,CA:FALSE -addext keyUsage=critical,digitalSignature,keyEncipherment`.

Sanity check the pair matches, and that the cert is a leaf:
```bash
diff <(openssl x509 -in vpn.crt -noout -pubkey) <(openssl rsa -in vpn.key -pubout) && echo "key matches cert"
openssl x509 -in vpn.crt -noout -text | grep -A2 'Basic Constraints'   # must read CA:FALSE
```


---

## Step 2 — Install the certificate + key

Two working routes. **Method A is simpler** (plain PEM in a JSON body, no base64, no `type`
enum) and is the one to try first.

### Method A — CMDB POST (verified on FortiOS 8.0.2 build 251)

```bash
FGT="10.0.0.5:8443"; TOKEN="PASTE_API_TOKEN"; VDOM="root"
BASE="https://$FGT/api/v2"

python3 - <<'PY' | curl -sk -X POST "$BASE/cmdb/vpn.certificate/local?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d @-
import json
print(json.dumps({"name": "vpn-cert-2026", "range": "vdom",
                  "certificate": open("vpn.crt").read(),
                  "private-key": open("vpn.key").read()}))
PY
# -> {"status":"success","http_status":200,...}
```

- `private-key` is **mandatory** — omit it and you get `-145` with
  `The field private-key is empty!` / `Attribute 'private-key' MUST be set.` (the whole cert
  is then rejected, so nothing is created).
- `range` is optional (`vdom` / `global`); an **unencrypted** key in `private-key` is fine, and
  setting `password` does not break the create.
- **`POST` is create-only.** Re-posting an existing `name` gives `-5`
  ("A duplicate entry already exists"), and re-posting the same cert *content* under a new name
  gives `-56` ("Certificate and CSR cannot both be empty" — same duplicate rule as the monitor
  import's `-328`).
- **To rotate a cert under its existing name, `PUT` it** — `PUT /api/v2/cmdb/vpn.certificate/local/<name>`
  with `{"certificate": ..., "private-key": ...}` replaces the content in place (verified: the
  stored SHA-256 fingerprint becomes the new one). **Do not send `range` on the PUT** — it is
  rejected with `-37` (`node_check_object fail! for range vdom`).
- The cert lands in the phase1 datasource straight away (verified with `set certificate ?`).

### Driver script

`examples/rotate-ipsec-cert.sh` does all of the above and reads the live config first — it
prints the phase1's current cert, the peer object it uses and **that peer's CA** (subject +
fingerprint), snapshots the phase1 fields, and uses them for the flip and the rollback:

```
FGT=<host:port> TOKEN=<token> PHASE1=to-branch bash examples/rotate-ipsec-cert.sh --snapshot-only
FGT=... bash examples/rotate-ipsec-cert.sh --dry-run          # everything except the flip
FGT=... bash examples/rotate-ipsec-cert.sh                    # rotate
FGT=... bash examples/rotate-ipsec-cert.sh --rollback <snapshot.json>
FGT=... bash examples/rotate-ipsec-cert.sh --retire-old       # delete the old cert after verify
```
It exits early with the list of available phase1 names if you name a phase1 that does not exist
(the usual cause of a `404`).

### Method B — monitor import (Fortinet's documented file-upload path)

```bash
# base64 of the FULL PEM text (armored) for BOTH files
CERT_B64=$(base64 -w0 vpn.crt)
KEY_B64=$(base64 -w0 vpn.key)

curl -sk -X POST "$BASE/monitor/vpn-certificate/local/import?vdom=$VDOM" \
  -H "Authorization: Bearer ***" -H "Content-Type: application/json" \
  -d "{\"type\":\"regular\",\"certname\":\"vpn-cert-2026\",\"scope\":\"vdom\",
       \"file_content\":\"$CERT_B64\",
       \"key_file_content\":\"$KEY_B64\",
       \"password\":\"\"}"
```

Body fields: `type` (**`regular`** for a cert + separate key file — see the type table
below), `certname` (name on the FortiGate), `scope` (`vdom` | `global`),
`file_content` (base64 PEM cert), `key_file_content` (base64 PEM key), `password`
(key password; `""` for an unencrypted key).

### Which `type` to use (verified on FortiOS 8.0.2 build 251)

| API `type` | GUI equivalent | Send | Result |
|---|---|---|---|
| **`regular`** | *Create/Import > Certificate* (cert **file** + key **file**) | `file_content` + `key_file_content`, both **armored PEM base64** | ✅ works |
| `pkcs12` | *Create/Import > Certificate > PKCS12* | `file_content` = base64 of the **.p12**, `password` = p12 password | ✅ works |
| `local` | *Create/Import > Certificate > Local Certificate* | cert only, **no key** (the key must already be on the box, e.g. a FortiGate-generated CSR) | ❌ `-396` if you pass a key |

`local` is not "local certificate" in the loose sense — it is the GUI's *Local Certificate*
case, which by definition carries **no private key**. Passing `key_file_content` with
`type: local` always fails with `-396` ("import failed"), whatever the encoding. Use
`regular`.

### Step 2b — (optional) import the peer's CA for verification

```bash
CA_B64=$(base64 -w0 remote-ca.crt)
curl -sk -X POST "$BASE/monitor/vpn-certificate/ca/import?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"type\":\"ca\",\"certname\":\"REMOTE-CA\",\"file_content\":\"$CA_B64\"}"
```

### Verify what actually landed (do not trust the 200 alone)

```bash
# CLI — prints the modulus of the cert AND of the stored key:
execute vpn certificate local verify <certname>
#   -> "Certificate file and private key file are matched."  == good
```


---

## Step 3 — Point the IPsec phase1-interface at the new certificate

This is the actual "rotate" — a partial update (`PUT`) of the phase1 object.

**Prerequisites — both are checked against a datasource and fail the whole PUT if wrong:**

1. `certificate` must name an installed **personal (leaf)** certificate (Step 1).
2. `peer` must name a **`config user peer` object** (or a group), not the certificate itself
   and not a CA certificate. Create it first if needed:
   ```bash
   # on the FortiGate CLI
   config user peer
       edit "fgt-peer"            # the object the phase1's `peer` will point at
           set ca "Fortinet_CA"   # or your own CA cert name
       next
   end
   ```
   `set peer <name>` accepts only names present in that table — `Fortinet_CA`, a local
   certificate name, or any other string returns `entry not found in datasource`.

**Pre-flight (cheap, catches a bad cert before touching a live tunnel):**

```bash
# on the FortiGate CLI — does the new cert appear in the phase1 datasource?
config vpn ipsec phase1-interface
    edit to-branch
        set certificate ?      # your cert must be listed
        abort
```
If it is missing, the PUT below will fail with `error: -1` — go back to Step 1 (the cert is
almost certainly CA:TRUE / has no keyUsage).

```bash
curl -sk -X PUT "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"authmethod":"signature",
       "certificate":["vpn-cert-2026"],
       "peer":"fgt-peer",
       "peertype":"any",
       "localid":"vpn-cert-2026",
       "localid-type":"fqdn",
       "send-cert-chain":"enable"}'
# -> {"status":"success","http_status":200,...}
```

| Field | Meaning |
|---|---|
| `authmethod` | `psk` or `signature`. Use `signature` for certificates. |
| `certificate` | **Array** of up to 4 local **leaf** cert names. |
| `peer` / `peergrp` | Name of a `config user peer` object (the CA/cert it trusts validates the remote). |
| `peertype` | `any` accepts the first matching cert; other values pin a specific peer ID. |
| `localid` / `localid-type` | Identity this FortiGate presents (`fqdn` or `asn1dn`). |
| `send-cert-chain` | `enable` to send the full chain (needed with intermediate CAs). |

Note: the *other* end must trust the certificate this end now presents (its own `user peer`
object must chain to your CA), or the tunnel renegotiates into a down state. Rotate both ends.

The change takes effect on the next IKE renegotiation. To force it immediately,
bounce the tunnel (CLI): `diagnose vpn ike gateway flush` (or `execute vpn ipsec
tunnel down/up`), or wait for the SA lifetime.

---

## Step 4 — Verify

```bash
# NOTE: use the Authorization header, not ?access_token= (see Notes & gotchas)
AUTH=(-H "Authorization: Bearer $TOKEN")

# which cert the phase1 now uses
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM"

# local certificates installed on the box (CMDB — the monitor list 404s on 8.0.2)
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.certificate/local?vdom=$VDOM"

# IPsec tunnel / SA status
curl -sk "${AUTH[@]}" "$BASE/monitor/vpn/ipsec?vdom=$VDOM"

# strongest check: does the stored key match the stored cert?  (CLI)
#   execute vpn certificate local verify <certname>
```

---

## Step 5 — Retire the old certificate (after cutover)

Delete through the **CMDB** table (the monitor DELETE path 404s):

```bash
curl -sk -X DELETE "$BASE/cmdb/vpn.certificate/local/vpn-cert-OLD?vdom=$VDOM" \
  -H "Authorization: Bearer $TOKEN"
# -> {"mkey":"vpn-cert-OLD","status":"success","http_status":200,...}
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

- **Use the `Authorization: Bearer <token>` header, not `?access_token=<token>`.**
  Measured on 8.0.2 build 251 with an `api-user` token: the query-string form returns
  **401 on every endpoint** (`monitor/system/status`, `cmdb/system/global`,
  `cmdb/firewall/address`, `cmdb/vpn.certificate/local` all tested), while the same token
  in the header returns 200. The Swagger `securityDefinition` still advertises the query
  param, and the `fortiapi.py` client sends both, which is why the client works — a bare
  `curl "...?access_token=..."` does not.
- **Auth header:** with a Bearer token no CSRF header is needed. If you use
  **session login** instead, mutating calls (`POST`/`PUT`/`DELETE`) require
  `-H "X-CSRFTOKEN: <ccsrftoken cookie value>"`.
- **base64 must be single-line** — always `base64 -w0`, or the JSON body breaks.
- **Encode the armored PEM, not the DER.** `base64 -w0 vpn.crt` / `vpn.key` (headers
  included) is what 8.0.2 accepts for `type: regular`. Sending the bare base64 of the
  DER bodies (a common recipe in the wild) fails with `-328`.
- **`scope` is not optional in practice:** `"scope":"vdom"` (or `global`).
- **There is no schema endpoint to probe:** `.../import?action=schema` returns `401`
  on this build; the field list below is from the Fortinet administration guide and
  confirmed by the working call.
- **The monitor cert list does not exist on 8.0.2:** `GET /monitor/vpn-certificate/local`
  → `404`. List certs from the CMDB table instead.
- **TLS:** `-sk` disables verification for the self-signed admin GUI; never skip
  verification for production integration.
- **VDOM:** every call carries `?vdom=<name>` (`root` by default).
- **`POST /api/v2/cmdb/vpn.certificate/local` DOES install a cert+key** (verified) — send
  `certificate` and `private-key` as plain PEM. The FortiOS *CLI* cannot do this
  (`config vpn certificate local` exposes only `private-key`, and pasting into it fails), which
  is why the CLI route needs `execute vpn certificate local import scp|tftp`; the API has no
  such limitation. The GET-only table is `certificate/local`, not `vpn.certificate/local`.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `error: -1` / HTTP 500 on the phase1 `PUT`, `revision_changed: false` | A datasource check failed. The CLI names it: `entry not found in datasource`. Either `certificate` isn't an installed **leaf** cert (CA:TRUE / no keyUsage — rebuild per Step 1), or `peer` isn't a `config user peer` object name. |
| `entry not found in datasource` on `set certificate <name>` | The cert exists but is not selectable: it's a CA certificate (`basicConstraints CA:TRUE`) or lacks `keyUsage`. `openssl req -x509` on OpenSSL 3.x produces exactly that. |
| Import returns 200 but the cert never appears anywhere | Same cause — the import itself doesn't validate the leaf/CA distinction, only the datasource does. |
| CMDB POST: `-145`, `The field private-key is empty!` | `private-key` is mandatory — send the PEM private key alongside `certificate`. |
| CMDB POST: `-56`, `Certificate and CSR cannot both be empty` | The same certificate content is already installed under another name (duplicate) — same rule as the monitor import's `-328`. Delete the old entry or update it in place. |
| CMDB POST: `-23` | `name` already exists on the box. |
| `-396` on import | You sent `type: "local"` **with** `key_file_content`. `local` = cert-only (key already on the box). Use `type: "regular"` for cert+key. |
| `-23` on import | The `certname` already exists on the box. Delete it (`DELETE /cmdb/vpn.certificate/local/<name>`) or pick another name. |
| `-328` on import | The same certificate **content** is already installed under another name (duplicate), or the cert/key pair can't be validated (mismatched pair, or DER-base64 instead of armored-PEM-base64). |
| `-324` on import | `file_content` is not a parseable certificate (wrong file, or double-encoded base64). |
| `-145` | "The imported local certificate is invalid" (e.g. full-armored PEM on older builds, or a cert whose key/CSR it can't associate). |
| `424` / 500 with no `error` code | A required field is missing — typically `key_file_content` for a cert+key import. |
| Cert imported but tunnel still on old cert | phase1 `PUT` didn't apply — check `?vdom=` and the phase1 name |
| Phase1 rejects `authmethod` | value must be `psk` or `signature` (not `cert`) |
| Peer won't come up | peer's CA not imported / `peer` name wrong / `localid` mismatch |
| `403` on writes | session auth without `X-CSRFTOKEN`, or accprofile lacks `vpngrp` |
| `404` on `DELETE /monitor/vpn-certificate/local/<name>` | wrong API family — delete via `DELETE /cmdb/vpn.certificate/local/<name>` |
| `404` on a phase1 `PUT`/`GET` | that phase1 name does not exist on this unit (e.g. `to-branch` exists on the hubs, `to-hub1`/`to-hub2` on the branch). List them: `.../phase1-interface?vdom=root&format=name` |
| CMDB POST: `-5` | "A duplicate entry already exists" — the `name` is taken. `PUT` the existing entry instead to rotate it in place. |
| CMDB PUT: `-37` | `range` (or another read-only field) was sent on the update. PUT only `certificate` + `private-key`. |
