#!/usr/bin/env python3
"""demo-cert-rotate.py - end-to-end demo of the IPsec cert-rotation REST API.

Auto-loads the FortiGate host / port / token / vdom from fortigate-api/devices.json
(so you never paste a token), then walks the WHOLE rotation on one unit and rolls
it back:

  1. pre-flight  auth + read the target phase1 + snapshot its current certificate
  2. TRAP        import a CA:TRUE cert -> the phase1 PUT is refused (error -3)
  3. LEAF        build + import a proper leaf -> the same phase1 PUT succeeds
  4. verify      read the phase1 back + the live tunnel state
  5. rollback    PUT the phase1 fields back from the snapshot
  6. cleanup     delete the two demo certs (unless --keep)

Usage:
  ./demo-cert-rotate.py                         # device 'hub2', phase1 'to-branch'
  ./demo-cert-rotate.py hub1
  ./demo-cert-rotate.py remote --phase1 to-hub1
  ./demo-cert-rotate.py --devices /path/devices.json --dry-run
  ./demo-cert-rotate.py --keep                  # leave the demo certs on the box

Needs: openssl + python3 (stdlib only). devices.json is auto-detected in the
parent directory (fortigate-api/), or pass --devices. Run it with any python3.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)                       # fortigate-api/
DEFAULT_DEVICES = os.path.join(PARENT, "devices.json")
sys.path.insert(0, PARENT)
from fortiapi import FortiGate, FortiAPIError         # noqa: E402

# ---- pretty output ---------------------------------------------------------
_TTY = sys.stdout.isatty()
def _c(code, s): return f"\033[{code}m{s}\033[0m" if _TTY else s
def hdr(s): print(_c("1;36", f"\n== {s} ").ljust(0) + (_c("1;36", "=" * max(0, 60 - len(s)))))
def ok(s):  print(f"  {_c('1;32', 'OK ')} {s}")
def bad(s): print(f"  {_c('1;31', 'XX ')} {s}")
def warn(s):print(f"  {_c('1;33', '!! ')} {s}")
def info(s):print(f"     {s}")


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def fingerprint(pem: str) -> str:
    r = sh(["openssl", "x509", "-noout", "-fingerprint", "-sha256"], input=pem)
    return r.stdout.strip().split("=")[-1] if r.stdout else "?"


def basic_constraints(path: str) -> str:
    r = sh(["openssl", "x509", "-in", path, "-noout", "-text"])
    for line in r.stdout.splitlines():
        if "CA:" in line and "Basic Constraints" not in line:
            return line.strip()
    return "(none)"


def gen_cert(name: str, target: str, leaf: bool):
    """Self-signed cert in `target`. leaf=False reproduces the `openssl req -new
    -x509` default (CA:TRUE, no keyUsage) = the trap; leaf=True is IKE-usable."""
    crt = os.path.join(target, name + ".crt")
    key = os.path.join(target, name + ".key")
    cmd = ["openssl", "req", "-new", "-x509", "-nodes", "-newkey", "rsa:2048",
           "-keyout", key, "-out", crt, "-days", "365", "-subj", f"/C=MY/O=Demo/CN={name}"]
    if leaf:
        cmd += ["-addext", "basicConstraints=critical,CA:FALSE",
                "-addext", "keyUsage=critical,digitalSignature,keyEncipherment",
                "-addext", "extendedKeyUsage=serverAuth,clientAuth"]
    r = sh(cmd)
    if not os.path.exists(crt):
        raise SystemExit("openssl failed:\n" + r.stderr)
    return crt, key


def api(fgt: FortiGate, method: str, path: str, body=None, params=None):
    """(status, dict). Never raises on an HTTP error - returns the body so the
    caller can print the FortiOS error (e.g. a phase1 500 with cli_error).
    `path` is a cmdb-relative path (vpn.ipsec/phase1-interface/x) or a full
    /api/... path for monitor endpoints."""
    try:
        return fgt._request(method, path, params=params, data=body)
    except FortiAPIError as e:
        try:
            return e.status_code, json.loads(e.body)
        except Exception:
            return e.status_code, {"_raw": e.body}


def install_cert(fgt: FortiGate, name: str, crt: str, key: str):
    body = {"name": name, "range": "vdom",
            "certificate": open(crt).read(), "private-key": open(key).read()}
    st, resp = api(fgt, "POST", "vpn.certificate/local", body)
    if resp.get("error") in (-5, -23):               # name taken -> rotate in place
        st, resp = api(fgt, "PUT", f"vpn.certificate/local/{name}",
                       {"certificate": open(crt).read(), "private-key": open(key).read()})
    return st, resp


def phase1_put(fgt: FortiGate, phase1: str, cert: str, peer: str, peertype: str):
    body = {"authmethod": "signature", "certificate": [{"name": cert}],
            "peer": peer, "peertype": peertype or "peer", "send-cert-chain": "enable"}
    return api(fgt, "PUT", f"vpn.ipsec/phase1-interface/{phase1}", body)


def tunnel_state(fgt: FortiGate) -> str:
    _, d = api(fgt, "GET", "/api/v2/monitor/vpn/ipsec")
    out = []
    for t in d.get("results", []) or []:
        pids = ", ".join(f"{p.get('p2name')}={p.get('status')}" for p in t.get("proxyid", []))
        out.append(f"{t.get('name')}[{pids}]")
    return "; ".join(out) or "(no tunnels)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Demo the IPsec cert-rotation REST API using devices.json.")
    ap.add_argument("device", nargs="?", default="hub2",
                    help="key in devices.json (hub1|hub2|remote) - default hub2")
    ap.add_argument("--devices", default=DEFAULT_DEVICES, help="path to devices.json")
    ap.add_argument("--phase1", default="to-branch", help="phase1-interface to rotate (default to-branch)")
    ap.add_argument("--dry-run", action="store_true", help="skip the phase1 flip (certs still created)")
    ap.add_argument("--keep", action="store_true", help="keep the demo certs after the run")
    ap.add_argument("--tag", default=None, help="suffix for the demo cert names (default: UTC timestamp)")
    args = ap.parse_args()

    if not os.path.exists(args.devices):
        bad(f"no devices.json at {args.devices}")
        return 2
    devs = json.load(open(args.devices))
    keys = [k for k in devs if not k.startswith("_")]
    if args.device not in devs:
        bad(f"device '{args.device}' not in {args.devices}; have: {keys}")
        return 2

    d = devs[args.device]
    vdom = d.get("vdom", "root")
    fgt = FortiGate(d["host"], token=d.get("token"), port=d.get("port", 443), vdom=vdom)
    tag = args.tag or _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    ca_name, leaf_name = f"demo-ca-{tag}", f"demo-leaf-{tag}"
    tmp = tempfile.mkdtemp(prefix="certdemo-")

    # ---- 1. pre-flight -----------------------------------------------------
    hdr(f"1. pre-flight   {args.device} -> {d['host']}:{d.get('port',443)}  vdom={vdom}")
    try:
        st = fgt.ping()
    except Exception as e:                                   # noqa: BLE001
        bad(f"auth failed against {d['host']}: {e}")
        return 1
    res = st.get("results", {})
    ok(f"auth OK: {res.get('hostname')}  {st.get('version')} build {st.get('build')}")

    st, p1 = api(fgt, "GET", f"vpn.ipsec/phase1-interface/{args.phase1}")
    if p1.get("status") != "success":
        bad(f"phase1 '{args.phase1}' not found on {args.device}.")
        _, names = api(fgt, "GET", "vpn.ipsec/phase1-interface", params={"format": "name"})
        info("available: " + ", ".join(r["name"] for r in names.get("results", [])))
        return 1
    r = p1["results"][0]
    cur = {
        "authmethod": r.get("authmethod", ""),
        "certificate": [{"name": (r.get("certificate") or [{}])[0].get("name", "")}],
        "peer": r.get("peer", ""),
        "peertype": r.get("peertype", "peer"),
        "send-cert-chain": r.get("send-cert-chain", "enable"),
    }
    ok(f"phase1 '{args.phase1}': authmethod={cur['authmethod']} "
       f"cert={cur['certificate'][0]['name']} peer={cur['peer']} ({cur['peertype']})")
    info(f"tunnel now: {tunnel_state(fgt)}")

    created = []                                             # demo certs to clean up
    try:
        # ---- 2. the CA trap ------------------------------------------------
        hdr("2. TRAP       import a CA:TRUE cert and point the phase1 at it")
        ca_crt, ca_key = gen_cert(ca_name, tmp, leaf=False)
        info(f"{ca_name}: openssl req -new -x509 default -> basicConstraints {basic_constraints(ca_crt)}")
        st, resp = install_cert(fgt, ca_name, ca_crt, ca_key)
        ok(f"import: HTTP {st} status={resp.get('status')}  (FortiOS accepts a CA cert on import)")
        created.append(ca_name)
        st, resp = phase1_put(fgt, args.phase1, ca_name, cur["peer"], cur["peertype"])
        if resp.get("status") == "success":
            warn("phase1 accepted the CA cert - unexpected (build behaves differently?)")
        else:
            bad(f"phase1 PUT refused: HTTP {st} error={resp.get('error')} status={resp.get('status')}")
            for e in resp.get("cli_error", []) or []:
                info(f"cli_error: {e}")
            info("^ a CA cert is not a selectable IKE certificate -> the API cannot see it.")

        # ---- 3. the leaf ---------------------------------------------------
        hdr("3. LEAF       build a proper leaf and point the phase1 at that")
        leaf_crt, leaf_key = gen_cert(leaf_name, tmp, leaf=True)
        info(f"{leaf_name}: basicConstraints {basic_constraints(leaf_crt)}")
        st, resp = install_cert(fgt, leaf_name, leaf_crt, leaf_key)
        ok(f"import: HTTP {st} status={resp.get('status')}")
        created.append(leaf_name)
        if args.dry_run:
            warn("--dry-run: skipping the phase1 flip")
        else:
            st, resp = phase1_put(fgt, args.phase1, leaf_name, cur["peer"], cur["peertype"])
            if resp.get("status") == "success":
                ok(f"phase1 PUT accepted: cert -> {leaf_name} (revision changed)")
            else:
                bad(f"phase1 PUT refused: HTTP {st} error={resp.get('error')} {resp.get('cli_error')}")

            # ---- 4. verify -------------------------------------------------
            hdr("4. verify")
            _, now = api(fgt, "GET", f"vpn.ipsec/phase1-interface/{args.phase1}")
            nr = now["results"][0]
            ok(f"phase1 config: cert={[c['name'] for c in (nr.get('certificate') or [])]} "
               f"peer={nr.get('peer')}")
            tstate = tunnel_state(fgt)
            info(f"tunnel: {tstate}")
            if "up" not in tstate.lower():
                warn("tunnel is not 'up': the peer does not trust a self-signed leaf yet "
                     "(this is the #1 real-world rotation failure - see the doc's Step 5).")
    finally:
        # ---- 5. rollback ---------------------------------------------------
        if not args.dry_run:
            hdr("5. rollback   restore the phase1 snapshot")
            st, resp = api(fgt, "PUT", f"vpn.ipsec/phase1-interface/{args.phase1}", cur)
            if resp.get("status") == "success":
                ok(f"phase1 restored: cert={cur['certificate'][0]['name']} peer={cur['peer']} authmethod={cur['authmethod']}")
            else:
                bad(f"rollback FAILED: HTTP {st} {resp.get('cli_error') or resp.get('error')}")
                info(f"manual restore fields: {json.dumps(cur)}")
            import time
            time.sleep(5)
            info(f"tunnel after rollback: {tunnel_state(fgt)}")

        # ---- 6. cleanup ----------------------------------------------------
        if created and not args.keep:
            hdr("6. cleanup    delete the demo certs")
            for n in created:
                st, resp = api(fgt, "DELETE", f"vpn.certificate/local/{n}")
                (ok if resp.get("status") == "success" else bad)(f"delete {n}: {resp.get('status')}")
        elif created:
            warn(f"--keep: left on the box: {', '.join(created)}")

    print()
    ok("demo complete.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
