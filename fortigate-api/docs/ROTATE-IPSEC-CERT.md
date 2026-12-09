# Rotating the IPsec VPN certificate on a FortiGate (REST API only)

How to replace the certificate an IPsec tunnel authenticates with, end to end, over the FortiOS
REST API. Applies to FortiOS 8.0 (the CMDB/monitor API shape is stable across 6.4–8.0).
**Every FortiGate interaction here is an API call** — no FortiOS CLI is used. `openssl` is used
only locally, to build the certificate and to inspect what the API returns.

Runnable script: [`examples/rotate-ipsec-cert.sh`](../examples/rotate-ipsec-cert.sh) — also
API-only; it reads the live phase1, the `user peer` and that peer's CA first, snapshots the
phase1 fields, and supports `--snapshot-only`, `--dry-run`, `--rollback <snapshot>` and
`--retire-old`.

Live demo: [`test-cert-rotate/demo-cert-rotate.py`](../test-cert-rotate/demo-cert-rotate.py) —
auto-loads hosts/tokens from `devices.json` and walks the whole flow on screen (`pre-flight →`
`CA:TRUE trap → leaf → flip → verify`), rolling back at the end. With **`--all`** it drives every
FortiGate in `devices.json` at once, and with **`--commit`** it installs one shared CA on all
units, signs a per-unit leaf, flips every phase1 and **keeps it — so every VPN ends up on the new
cert** (undo with `--restore <snapshot>`).

**Low-downtime rolling rotation.** A cert change only costs downtime if the *CA* (the peers'
trust) changes — that drops the tunnel until the far end is rotated too. So for a live pair, keep
the CA and rotate only leaves, one unit at a time:

```bash
./demo-cert-rotate.py --all --commit --persist-ca        # ONCE: move every unit onto the saved CA
./demo-cert-rotate.py --rolling --persist-ca hub1 hub2   # re-leaf hub1, wait for its VPN, then hub2
```

`--persist-ca` stores the CA under `test-cert-rotate/demo-ca/` and reuses it, so every later run
just swaps a leaf and the trust never moves. `--rolling` does the targets sequentially, waiting for
each unit's VPN to come back before touching the next, and stops the roll if a unit does not
recover. Measured on the lab (branch FortiGate pinging an App VM across the roll): the **hub1**
rekey cost a single ~5 s gap — the branch's BGP path reconverged onto the other hub — and the
**hub2** rekey cost **nothing** (the branch had already moved off it). A tighter DPD
(`dpd-retrycount 1` / `dpd-retryinterval 1`) or BGP multipath would shrink that last gap.

---

## What you need

| Item | Notes |
|---|---|
| **X.509 certificate, PEM** | `vpn.crt`. RSA or EC. Self-signed (demo) or CA-signed (prod). |
| **Matching private key, PEM** | `vpn.key`, **unencrypted** (`-----BEGIN PRIVATE KEY-----`). |
| *(alternative)* | A single **PKCS#12** `.p12/.pfx` + its password instead of cert+key. |
| **REST API token** | From a `config system api-user` (see main README). |
| **Admin port** | e.g. `8443`. |

> **Key point:** a cert+key is installed either through the **CMDB** table
> (`POST /api/v2/cmdb/vpn.certificate/local`, plain PEM — simplest) or the **monitor** import
> (`POST /api/v2/monitor/vpn-certificate/local/import`, base64). Either way the IPsec phase1
> references the cert by name and the cert must be a **leaf**. (The `certificate.*` namespace,
> `/api/v2/cmdb/certificate/local`, is GET-only — a different table from `vpn.certificate.local`.)

---

## Step 1 — Create the certificate + key (local openssl)

The certificate must be a **personal (leaf) certificate**: `basicConstraints=CA:FALSE` plus
`keyUsage`/`extendedKeyUsage`. FortiOS accepts anything on import but silently refuses to offer a
CA certificate as an IPsec certificate (see the trap below).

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

# base64 as a SINGLE line (-w0) — needed for the monitor import in Step 2B
CERT_B64=$(base64 -w0 vpn.crt)
KEY_B64=$(base64 -w0 vpn.key)
```

> **Trap: `openssl req -new -x509 ...` produces a CA certificate.** On OpenSSL 3.x that one-shot
> form defaults to `basicConstraints=critical,CA:TRUE` with no `keyUsage` at all. Every install
> path still returns `status: success`, but the cert can never be used for IKE: the phase1 `PUT`
> fails with **`error: -3`, HTTP 500** and `revision_changed: false`, `cli_error` naming the cert
> (`["entry not found in datasource", "value parse error before '<name>'", ...]`). Build the leaf with an
> explicit `-extfile` (as above), or pass
> `-addext basicConstraints=critical,CA:FALSE -addext keyUsage=critical,digitalSignature,keyEncipherment`.

Local sanity checks (the API-side equivalents are in Step 2C):
```bash
diff <(openssl x509 -in vpn.crt -noout -pubkey) <(openssl rsa -in vpn.key -pubout) && echo "key matches cert"
openssl x509 -in vpn.crt -noout -text | grep -A2 'Basic Constraints'   # must read CA:FALSE
```

---

## Step 2 — Install the certificate + key

```bash
FGT="10.0.0.5:8443"; TOKEN="PASTE_API_TOKEN"; VDOM="root"
BASE="https://$FGT/api/v2"
AUTH=(-H "Authorization: Bearer $TOKEN")
JSON=(-H "Content-Type: application/json")
```

### Method A — CMDB `POST` / `PUT` (simplest: plain PEM, no base64, no `type` enum)

```bash
# create
python3 - <<'PY' > /tmp/cert.json
import json
print(json.dumps({"name": "vpn-cert-2026", "range": "vdom",
                  "certificate": open("vpn.crt").read(),
                  "private-key": open("vpn.key").read()}))
PY
curl -sk -X POST "$BASE/cmdb/vpn.certificate/local?vdom=$VDOM" "${AUTH[@]}" "${JSON[@]}" -d @/tmp/cert.json
# -> {"status":"success","http_status":200,...}

# rotate under the SAME name (POST is create-only — see below)
python3 - <<'PY' > /tmp/cert-upd.json
import json
print(json.dumps({"certificate": open("vpn.crt").read(),
                  "private-key": open("vpn.key").read()}))
PY
curl -sk -X PUT "$BASE/cmdb/vpn.certificate/local/vpn-cert-2026?vdom=$VDOM" "${AUTH[@]}" "${JSON[@]}" -d @/tmp/cert-upd.json
```

- `private-key` is **mandatory** — omit it and the whole request fails with `-145`
  (`The field private-key is empty!` / `Attribute 'private-key' MUST be set.`) and nothing is
  created.
- `range` is optional (`vdom` / `global`); an **unencrypted** key in `private-key` is fine, and
  setting `password` does not break the create.
- **`POST` is create-only.** An existing `name` gives `-5` ("A duplicate entry already exists");
  the same cert *content* under a different name gives `-56` ("Certificate and CSR cannot both be
  empty" — the duplicate rule).
- **`PUT` replaces the content in place** (verified: the stored SHA-256 fingerprint becomes the
  new one). **Never send `range` on the PUT** — it is rejected with `-37`
  (`node_check_object fail! for range vdom`).

### Method B — monitor import (Fortinet's documented file-upload path)

```bash
curl -sk -X POST "$BASE/monitor/vpn-certificate/local/import?vdom=$VDOM" \
  "${AUTH[@]}" "${JSON[@]}" \
  -d "{\"type\":\"regular\",\"certname\":\"vpn-cert-2026\",\"scope\":\"vdom\",
       \"file_content\":\"$CERT_B64\",
       \"key_file_content\":\"$KEY_B64\",
       \"password\":\"\"}"
```

Body fields: `type` (**`regular`** for a cert + separate key file — see the type table below),
`certname`, `scope` (`vdom` | `global`), `file_content` (base64 PEM cert),
`key_file_content` (base64 PEM key), `password` (key password; `""` if unencrypted).

| API `type` | GUI equivalent | Send | Result |
|---|---|---|---|
| **`regular`** | *Create/Import > Certificate* (cert file + key file) | `file_content` + `key_file_content`, both **armored PEM base64** | ✅ works |
| `pkcs12` | *Create/Import > Certificate > PKCS12* | `file_content` = base64 of the **.p12**, `password` = p12 password | ✅ works |
| `local` | *Create/Import > Certificate > Local Certificate* | cert only, **no key** (key already on the box, e.g. a FortiGate-generated CSR) | ❌ `-396` if you pass a key |

`local` is the GUI's *Local Certificate* case, which by definition carries **no private key**.
Passing `key_file_content` with `type: local` always fails with `-396`, whatever the encoding.

### Step 2C — Verify the install over the API (do not trust the 200 alone)

```bash
# read the entry back and compare its fingerprint with the local file
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.certificate/local/vpn-cert-2026?vdom=$VDOM" | python3 -c '
import sys, json, subprocess
r = json.load(sys.stdin)["results"][0]
text = subprocess.run(["openssl", "x509", "-noout", "-text"], input=r["certificate"],
                      capture_output=True, text=True).stdout
print(subprocess.run(["openssl", "x509", "-noout", "-subject", "-fingerprint", "-sha256"],
                     input=r["certificate"], capture_output=True, text=True).stdout.strip())
print("basicConstraints:", "CA:FALSE (leaf, usable)" if "CA:FALSE" in text
      else "NOT a leaf - the phase1 will reject this cert")'
openssl x509 -in vpn.crt -noout -fingerprint -sha256     # must match the fingerprint above
```

That proves the cert **content** on the box is the file you built (fingerprint) and that it is a
**leaf** (so the phase1 will accept it). The stored *private key* is never returned by the API, so
a key/cert match cannot be re-checked after the fact — the guard is on the way in: the CMDB path
refuses a cert without `private-key` (`-145`), and a wrong key fails the tunnel at IKE time
(Step 4).

### Step 2D — Trust material for the far end (usually required)

A peer validates the certificate this unit presents. Import the peer's CA and point a
`user peer` object at it — all over the API:

```bash
# 1) import the peer's CA certificate (monitor API; the CMDB `ca` table does NOT accept a PEM —
#    POST /cmdb/vpn.certificate/ca fails with -146 "The field ca is empty!")
python3 - <<'PY' > /tmp/ca.json
import base64, json
print(json.dumps({"import_method": "file", "scope": "vdom",
                  "file_content": base64.b64encode(open("remote-ca.crt", "rb").read()).decode()}))
PY
curl -sk -X POST "$BASE/monitor/vpn-certificate/ca/import?vdom=$VDOM" "${AUTH[@]}" "${JSON[@]}" -d @/tmp/ca.json

# 2) find the name FortiOS gave it (this endpoint has no `certname` field — it auto-names the
#    object: CA_Cert_1, CA_Cert_2, ...)
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.certificate/ca?vdom=$VDOM" | python3 -c '
import sys, json
print([r["name"] for r in json.load(sys.stdin)["results"] if r["source"] != "bundle"])'

# 3) create the user-peer object the phase1 will point at
curl -sk -X POST "$BASE/cmdb/user/peer?vdom=$VDOM" "${AUTH[@]}" "${JSON[@]}" \
  -d '{"name":"fgt-peer","ca":"CA_Cert_1","mandatory-ca-verify":"enable"}'
```

A peer certificate that is not a CA (a self-signed leaf) is imported the same way with
`POST /monitor/vpn-certificate/remote/import` (body: `scope` + `file_content`, also auto-named),
or pinned by subject with the `user peer` object's `subject`/`cn` fields instead of `ca`.

---

## Step 3 — Point the IPsec phase1-interface at the new certificate

This is the actual "rotate" — a partial `PUT` of the phase1 object.

**Pre-flight over the API** (read-only; catches a bad cert before touching a live tunnel):

```bash
# 1) the cert exists and is a leaf (Step 2C)
# 2) the peer object exists (a name from this list)
curl -sk "${AUTH[@]}" "$BASE/cmdb/user/peer?vdom=$VDOM&format=name"
# 3) the current phase1 state, which is also what you roll back to
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM"
```

```bash
curl -sk -X PUT "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM" \
  "${AUTH[@]}" "${JSON[@]}" \
  -d '{"authmethod":"signature",
       "certificate":[{"name":"vpn-cert-2026"}],
       "peer":"fgt-peer",
       "peertype":"peer",
       "send-cert-chain":"enable"}'
# -> {"status":"success","http_status":200,...}
```

| Field | Meaning |
|---|---|
| `authmethod` | `psk` or `signature`. Use `signature` for certificates. |
| `certificate` | **Array of objects** (`[{"name":"<cert>"}]`), up to 4 local **leaf** certs — the GET returns this shape, so PUT it back the same way. |
| `peer` / `peergrp` | Name of a `user peer` object (its CA/cert validates the remote). A cert name or CA name here fails. |
| `peertype` | `any` \| `one` \| `dialup` \| `peer` \| `peergrp`. |
| `localid` / `localid-type` | Identity this FortiGate presents (`auto`/`fqdn`/`asn1dn`/…). |
| `send-cert-chain` | `enable` to send the full chain (needed with intermediate CAs). |

Both preconditions are **datasource checks**, and either one failing returns the same generic
answer: `error: -1`, `http_status: 500`, `cli_error: []`, `revision_changed: false`. Nothing tells
you which field was wrong — that is why the pre-flight above exists.

The far end must trust the certificate this end now presents (its own `user peer` object must
chain to your CA), or the tunnel renegotiates into a down state. Rotate **both** ends.

---

## Step 4 — Verify

```bash
AUTH=(-H "Authorization: Bearer $TOKEN")

# the phase1 now uses the new cert
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.ipsec/phase1-interface/to-branch?vdom=$VDOM" | python3 -c '
import sys, json
r = json.load(sys.stdin)["results"][0]
print("cert:", [c["name"] for c in (r.get("certificate") or [])],
      "| peer:", r.get("peer"), "| authmethod:", r.get("authmethod"))'

# the tunnel state and traffic counters (the real proof)
curl -sk "${AUTH[@]}" "$BASE/monitor/vpn/ipsec?vdom=$VDOM" | python3 -c '
import sys, json
for t in json.load(sys.stdin).get("results", []):
    for p in t.get("proxyid", []):
        print("tunnel %s/%s: %s  in=%s out=%s  expire=%s" % (
            t["name"], p["p2name"], p["status"],
            p.get("incoming_bytes"), p.get("outgoing_bytes"), p.get("expire")))'

# the cert store (CMDB; the monitor cert list 404s on 8.0.2)
curl -sk "${AUTH[@]}" "$BASE/cmdb/vpn.certificate/local?vdom=$VDOM&format=name"
```

A tunnel reading `status: up` with non-zero counters after the flip is the end-to-end proof. If it
reads down, the far end rejected the new certificate (Step 2D) — roll back with a second `PUT` of
the phase1 fields you read in the pre-flight.

---

## Step 5 — Retire the old certificate (after cutover)

```bash
curl -sk -X DELETE "$BASE/cmdb/vpn.certificate/local/vpn-cert-OLD?vdom=$VDOM" "${AUTH[@]}"
# -> {"mkey":"vpn-cert-OLD","status":"success","http_status":200,...}
```

---

## Zero-downtime rotation sequence

1. Install the **new** cert under a new name (Step 2) — keep the old one installed.
2. Make sure the far end trusts it (Step 2D), then flip the phase1 (Step 3) — on **both** ends.
3. Confirm `monitor/vpn/ipsec` reports the tunnel `up` with counters moving (Step 4).
4. **Then** delete the old cert (Step 5).

Rollback is a second phase1 `PUT` with the fields you read in Step 3 — the old cert is still
installed, so it is instant.

---

## What the API cannot do on 8.0.2 (and what to use instead)

These were probed on FortiOS 8.0.2 build 251 and return `404` (no such endpoint), so there is no
API equivalent:

| Operation | API | Workaround, still API-only |
|---|---|---|
| Verify a stored cert matches its stored key | — | Cannot be re-checked (the key is never returned). Guarantee it on the way in: the CMDB POST rejects a key-less cert (`-145`), and the tunnel status in Step 4 proves the key works. |
| List the certs the phase1 will accept | — | Read the cert back and check `basicConstraints` yourself (Step 2C). |
| Flush/restart an IKE gateway, bring a tunnel down/up | `monitor/vpn/ipsec/{flush,clear,tunnel,ike/gateway,tunnel/down,tunnel/up}` all 404 | Change the phase1 (`PUT`) — that re-negotiates — or wait for the SA lifetime; watch `expire` in `monitor/vpn/ipsec`. |
| List local certificates via monitor | `/monitor/vpn-certificate/local` → 404 | `GET /cmdb/vpn.certificate/local` (and `/ca`, `/remote`). |
| Probe a monitor endpoint's field list | `.../import?action=schema` → 401 | The field lists in this document, all confirmed by working calls. |

---

## Notes & gotchas

- **Use the `Authorization: Bearer <token>` header, not `?access_token=<token>`.** Measured on
  8.0.2 build 251 with an `api-user` token: the query-string form returns **401 on every endpoint**
  (`monitor/system/status`, `cmdb/system/global`, `cmdb/firewall/address`,
  `cmdb/vpn.certificate/local` all tested), while the same token in the header returns 200. The
  Swagger `securityDefinition` still advertises the query param and `fortiapi.py` sends both,
  which is why the client works — a bare `curl "...?access_token=..."` does not.
- With a Bearer token no CSRF header is needed. With **session login** instead, mutating calls
  (`POST`/`PUT`/`DELETE`) require `-H "X-CSRFTOKEN: <ccsrftoken cookie value>"`.
- **base64 must be single-line** (`base64 -w0`) and must be the **armored PEM**, not the DER
  body — DER base64 fails with `-328`.
- `"scope":"vdom"` (or `global`) is required on the monitor import endpoints.
- Every call carries `?vdom=<name>` (`root` by default).
- `-sk` disables TLS verification for the self-signed admin GUI; never skip it for production.
- `POST /api/v2/cmdb/vpn.certificate/local` genuinely installs a cert+key, unlike the GET-only
  `certificate/local` table — do not confuse the two namespaces.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `error: -3` / HTTP 500 on the phase1 `PUT`, `revision_changed: false`, `cli_error: ["entry not found in datasource", "value parse error before '<name>'", ...]` | A datasource check failed: `certificate` is not an installed **leaf** cert (CA:TRUE / no `keyUsage` — rebuild per Step 1), or `peer` is not a `user peer` object name. The `cli_error` names the offending value; the FortiOS CLI `set certificate ?` / `set peer ?` in the tunnel confirms which datasource it belongs to. (Older builds report this same condition as `error: -1` with an empty `cli_error`.) |
| Install returns 200 but the tunnel `PUT` fails with `-3` (or `-1`) | The cert is a CA certificate. `openssl req -x509` on OpenSSL 3.x produces exactly that; rebuild as a leaf. |
| CMDB POST: `-145`, `The field private-key is empty!` | `private-key` is mandatory — send the PEM private key with the certificate. |
| CMDB POST: `-5` | "A duplicate entry already exists" — the `name` is taken. `PUT` that entry to rotate in place. |
| CMDB POST: `-56` | The same certificate content is installed under another name (duplicate). |
| CMDB PUT: `-37` | `range` (or another read-only field) was sent on the update. PUT only `certificate` + `private-key`. |
| CMDB CA POST: `-146`, `The field ca is empty!` | The `ca` table does not accept a PEM by POST. Use `POST /monitor/vpn-certificate/ca/import`. |
| monitor import: `-396` | You sent `type: "local"` **with** `key_file_content`. `local` = cert-only. Use `type: "regular"`. |
| monitor import: `-23` | The `certname` already exists. Delete it or pick another name. |
| monitor import: `-328` | The same certificate content is already installed, or the content is not armored PEM base64. |
| monitor import: `-324` | `file_content` is not a parseable certificate (wrong file, double-encoded base64). |
| monitor import: `424` / 500 with no `error` code | A required field is missing — usually `key_file_content` for a cert+key import, or `scope`. |
| `404` on a phase1 `GET`/`PUT` | That phase1 does not exist on this unit — e.g. `to-branch` is on the hubs, `to-hub1`/`to-hub2` on the branch. List them: `.../phase1-interface?vdom=root&format=name`. |
| `404` on `DELETE /monitor/vpn-certificate/local/<name>` | Wrong API family — delete via `DELETE /cmdb/vpn.certificate/local/<name>`. |
| Phase1 rejects `authmethod` | Value must be `psk` or `signature` (not `cert`). |
| Peer will not come up | The peer's CA/cert was not imported, the `peer` name is wrong, or `localid` does not match. |
| `403` on writes | Session auth without `X-CSRFTOKEN`, or the accprofile lacks `vpngrp`. |
