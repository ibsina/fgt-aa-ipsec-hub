#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Rotate the certificate an IPsec phase1-interface authenticates with, over the
# FortiOS REST API — with a state snapshot, verification and one-command rollback.
# ---------------------------------------------------------------------------
# The script READS the live config first (the phase1, the user-peer object it
# points at, and that peer's CA) and drives the rest from what it finds:
#   * the phase1's current cert name becomes the "old" cert to retire,
#   * the existing peer/peertype are kept unless PEER_OVERRIDE says otherwise,
#   * the peer's CA is printed, because a new cert the far end does not trust
#     will bring the tunnel down — that is the #1 way a rotation fails.
#
# Modes
#   (default)            snapshot -> make+install cert -> flip phase1 -> verify
#   --snapshot-only      print the current state, change nothing
#   --rollback <file>    PUT the phase1 fields back from a snapshot
#   --dry-run            do everything except the phase1 PUT (and never retire)
#   --retire-old         delete the previous cert after a successful flip
#
# Usage: edit/export the variables, then run.  Needs: openssl, curl, python3.
# ---------------------------------------------------------------------------
set -euo pipefail

FGT="${FGT:-10.0.0.5:8443}"         # FortiGate host:admin-port
TOKEN="${TOKEN:-PASTE_API_TOKEN}"   # REST API token (Authorization: Bearer)
VDOM="${VDOM:-root}"
PHASE1="${PHASE1:-to-branch}"       # phase1-interface to rotate
NEWCERT="${NEWCERT:-vpn-cert-$(date +%Y%m%d%H%M)}"   # name for the new cert
PEER_OVERRIDE="${PEER_OVERRIDE:-}"  # user-peer object for the new cert (default: keep current)
SNAPSHOT="${SNAPSHOT:-}"            # snapshot file to write (default rotate-<phase1>-<ts>.snapshot.json)

BASE="https://$FGT/api/v2"
AUTH=(-H "Authorization: Bearer $TOKEN")
JSON=(-H "Content-Type: application/json")

MODE=rotate
ROLLBACK_FILE=""
RETIRE_OLD=0
DRY_RUN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --snapshot-only) MODE=snapshot ;;
    --rollback)      MODE=rollback; ROLLBACK_FILE="${2:?--rollback needs a snapshot file}"; shift ;;
    --dry-run)       DRY_RUN=1 ;;
    --retire-old)    RETIRE_OLD=1 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done

api() {  # api <METHOD> <path after /api/v2> [json-body]
  local method="$1" path="$2" body="${3:-}"
  if [ -n "$body" ]; then
    curl -sk -X "$method" "$BASE/$path" "${AUTH[@]}" "${JSON[@]}" -d "$body"
  else
    curl -sk -X "$method" "$BASE/$path" "${AUTH[@]}"
  fi
}

jq_py() {  # jq_py '<python expression over `d`>' — JSON on stdin
  python3 -c "import sys,json; d=json.load(sys.stdin); print($1)"
}

# --- 0. pre-flight: token good? phase1 exists? -----------------------------
echo "== $FGT  vdom=$VDOM  phase1=$PHASE1"
P1_JSON="$(api GET "cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM")"
if ! printf '%s' "$P1_JSON" | jq_py 'd.get("status")' | grep -qx success; then
  echo "!! cannot read phase1 '$PHASE1'. phase1 interfaces that exist:"
  api GET "cmdb/vpn.ipsec/phase1-interface?vdom=$VDOM&format=name" \
    | jq_py '[r["name"] for r in d["results"]]'
  exit 1
fi

# --- 1. snapshot the current state (this is exactly what rollback restores) -
CUR_STATE="$(printf '%s' "$P1_JSON" | python3 -c '
import sys, json
r = json.load(sys.stdin)["results"][0]
cert = (r.get("certificate") or [{}])[0].get("name", "")
print("\t".join(str(x) for x in [
    cert, r.get("peer", ""), r.get("peertype", ""), r.get("authmethod", ""),
    r.get("remote-gw", ""), r.get("localid", ""), r.get("localid-type", ""),
    r.get("send-cert-chain", "")]))
')"
IFS=$'\t' read -r CUR_CERT CUR_PEER CUR_PEERTYPE CUR_AUTHMETHOD CUR_REMOTEGW \
              CUR_LOCALID CUR_LOCALID_TYPE CUR_CHAIN <<<"$CUR_STATE"

PEER_JSON="$(api GET "cmdb/user/peer/$CUR_PEER?vdom=$VDOM" || true)"
CUR_PEER_CA="$(printf '%s' "$PEER_JSON" | jq_py 'd["results"][0].get("ca","")' || echo "")"
CA_PEM=""
if [ -n "$CUR_PEER_CA" ]; then
  CA_PEM="$(api GET "cmdb/vpn.certificate/ca/$CUR_PEER_CA?vdom=$VDOM" \
            | jq_py 'd["results"][0].get("ca","")' || echo "")"
fi

echo "   authmethod : $CUR_AUTHMETHOD   remote-gw: $CUR_REMOTEGW"
echo "   certificate: $CUR_CERT"
echo "   peer       : $CUR_PEER (peertype $CUR_PEERTYPE) -> ca: ${CUR_PEER_CA:-none}"
if [ -n "$CA_PEM" ]; then
  printf '%s' "$CA_PEM" | openssl x509 -noout -subject -fingerprint -sha256 2>/dev/null \
    | sed 's/^/   peer CA: /' || true
fi
echo "   tunnel     : $(api GET "monitor/vpn/ipsec?vdom=$VDOM" \
  | jq_py '", ".join(t["name"]+"="+str([p["status"] for p in t.get("proxyid",[])]) for t in d.get("results",[]))' \
  2>/dev/null || echo n/a)"

SNAPSHOT="${SNAPSHOT:-rotate-${PHASE1}-$(date +%Y%m%d-%H%M%S).snapshot.json}"
if [ "$MODE" != rollback ]; then
  printf '%s' "$P1_JSON" | python3 -c '
import json,sys
d=json.load(sys.stdin)["results"][0]
keep=("authmethod","certificate","peer","peergrp","peertype","localid","localid-type","send-cert-chain")
fields={k:d.get(k) for k in keep}
# the GET echoes q_origin_key inside each certificate entry; drop it so the
# snapshot can be PUT straight back
fields["certificate"]=[{"name":c["name"]} for c in (fields.get("certificate") or [])]
json.dump({"phase1":d["name"],"vdom":sys.argv[2],"peer_ca":sys.argv[3],"fields":fields},
          open(sys.argv[1],"w"), indent=2)
' "$SNAPSHOT" "$VDOM" "$CUR_PEER_CA"
  echo "   snapshot   : $SNAPSHOT"
fi

if [ "$MODE" = snapshot ]; then
  echo "== snapshot only — nothing changed."
  exit 0
fi

# --- 2. rollback mode ------------------------------------------------------
if [ "$MODE" = rollback ]; then
  [ -f "$ROLLBACK_FILE" ] || { echo "!! no such snapshot: $ROLLBACK_FILE" >&2; exit 1; }
  echo "== rolling back $PHASE1 from $ROLLBACK_FILE"
  BODY="$(python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["fields"]))' \
          "$ROLLBACK_FILE")"
  echo "   PUT $BODY"
  api PUT "cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM" "$BODY" | jq_py \
    '"   -> status=%s http=%s err=%s cli_error=%s" % (d.get("status"), d.get("http_status"), d.get("error"), d.get("cli_error"))'
  api GET "cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM" | python3 -c '
import sys,json
r=json.load(sys.stdin)["results"][0]
print("   now:", [c["name"] for c in (r.get("certificate") or [])],
      "| peer", r.get("peer"), "| authmethod", r.get("authmethod"))'
  exit 0
fi

# --- 3. build a LEAF cert (CA:FALSE + keyUsage, else FortiOS won't offer it) -
echo "== generating leaf cert + key"
cat > leaf.ext <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth,clientAuth
subjectAltName=DNS:$NEWCERT
EOF
openssl genrsa -out vpn.key 2048
openssl req -new -key vpn.key -out vpn.csr -subj "/C=MY/O=Demo/CN=$NEWCERT"
openssl x509 -req -in vpn.csr -signkey vpn.key -out vpn.crt -days 365 -sha256 -extfile leaf.ext
openssl x509 -in vpn.crt -noout -subject | sed 's/^/   /'
echo -n "   basicConstraints: "
openssl x509 -in vpn.crt -noout -text | grep -A1 'Basic Constraints' | tail -1 | xargs

# --- 4. install it (CMDB POST to create; PUT if the name already exists) ----
# POST is create-only (-5 "duplicate entry" if the name is taken), so rotating a
# cert under its EXISTING name needs a PUT. PUT must NOT carry `range` (-37).
INSTALL_BODY="$(python3 - "$NEWCERT" <<'PY'
import json, sys
print(json.dumps({"name": sys.argv[1], "range": "vdom",
                  "certificate": open("vpn.crt").read(),
                  "private-key": open("vpn.key").read()}))
PY
)"
UPDATE_BODY="$(python3 - <<'PY'
import json
print(json.dumps({"certificate": open("vpn.crt").read(),
                  "private-key": open("vpn.key").read()}))
PY
)"
LOCAL_FP="$(openssl x509 -in vpn.crt -noout -fingerprint -sha256 | cut -d= -f2)"
if [ "$DRY_RUN" = 1 ]; then
  echo "== dry run: would install $NEWCERT (POST, or PUT if the name exists) with fingerprint"
  echo "   $LOCAL_FP"
  echo "== dry run: phase1 untouched. Snapshot to roll back from if you apply: $SNAPSHOT"
  exit 0
fi
echo "== installing $NEWCERT (fingerprint $LOCAL_FP)"
INSTALL_RESP="$(api POST "cmdb/vpn.certificate/local?vdom=$VDOM" "$INSTALL_BODY")"
if printf '%s' "$INSTALL_RESP" | grep -qE '"error":-(5|23)\b'; then
  echo "   name already exists -> updating it in place (PUT)"
  INSTALL_RESP="$(api PUT "cmdb/vpn.certificate/local/$NEWCERT?vdom=$VDOM" "$UPDATE_BODY")"
fi
printf '%s' "$INSTALL_RESP" | jq_py \
  '"   -> status=%s http=%s err=%s cli_error=%s" % (d.get("status"), d.get("http_status"), d.get("error"), d.get("cli_error"))'
api GET "cmdb/vpn.certificate/local/$NEWCERT?vdom=$VDOM" | python3 -c '
import sys, json, subprocess
r = json.load(sys.stdin)["results"][0]
stored = subprocess.run(["openssl", "x509", "-noout", "-fingerprint", "-sha256"],
                        input=r.get("certificate", ""), capture_output=True, text=True).stdout
stored = stored.strip().split("=")[-1]
print("   stored fingerprint:", stored, "(source %s)" % r.get("source"))
print("   matches the file  :", "yes" if stored == sys.argv[1] else "NO")' "$LOCAL_FP"

# --- 5. flip the phase1 to it ---------------------------------------------
NEW_PEER="${PEER_OVERRIDE:-$CUR_PEER}"
PUT_BODY="$(python3 -c '
import json,sys
print(json.dumps({"authmethod":"signature",
                  "certificate":[{"name":sys.argv[1]}],
                  "peer":sys.argv[2],
                  "peertype":sys.argv[3] or "peer",
                  "send-cert-chain":"enable"}))' "$NEWCERT" "$NEW_PEER" "$CUR_PEERTYPE")"
echo "== PUT phase1 $PHASE1 -> cert $NEWCERT, peer $NEW_PEER"
echo "   $PUT_BODY"
if [ "$DRY_RUN" = 1 ]; then
  echo "== dry run: phase1 untouched. Snapshot to roll back from if you apply: $SNAPSHOT"
  exit 0
fi
api PUT "cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM" "$PUT_BODY" | jq_py \
  '"   -> status=%s http=%s err=%s cli_error=%s" % (d.get("status"), d.get("http_status"), d.get("error"), d.get("cli_error"))'

# --- 6. verify: config, then the live tunnel ------------------------------
echo "== verify"
api GET "cmdb/vpn.ipsec/phase1-interface/$PHASE1?vdom=$VDOM" | python3 -c '
import sys,json
r=json.load(sys.stdin)["results"][0]
print("   config :", [c["name"] for c in (r.get("certificate") or [])],
      "| peer", r.get("peer"), "| peertype", r.get("peertype"))'
api GET "monitor/vpn/ipsec?vdom=$VDOM" | python3 -c '
import sys, json
for t in json.load(sys.stdin).get("results", []):
    for p in t.get("proxyid", []):
        print("   tunnel %s/%s: %s  in=%s out=%s" % (
            t["name"], p["p2name"], p["status"],
            p.get("incoming_bytes"), p.get("outgoing_bytes")))'
echo "   not 'up'? the far end does not trust the new cert yet."
echo "   rollback:  $0 --rollback $SNAPSHOT   (same FGT/TOKEN/VDOM/PHASE1 env)"

# --- 7. retire the previous cert (opt-in, only after a good verify) --------
if [ "$RETIRE_OLD" = 1 ] && [ -n "$CUR_CERT" ] && [ "$CUR_CERT" != "$NEWCERT" ]; then
  echo "== retiring old cert $CUR_CERT"
  api DELETE "cmdb/vpn.certificate/local/$CUR_CERT?vdom=$VDOM" | jq_py \
    '"   -> status=%s http=%s" % (d.get("status"), d.get("http_status"))'
fi
