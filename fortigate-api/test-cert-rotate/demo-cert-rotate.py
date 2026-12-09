#!/usr/bin/env python3
"""demo-cert-rotate.py - end-to-end demo of the IPsec cert-rotation REST API.

Auto-loads host / port / token / vdom from fortigate-api/devices.json (so you
never paste a token), then walks the WHOLE rotation on ONE unit - or on EVERY
unit at once (--all) for a coordinated rotation:

  1. pre-flight  auth + read the target phase1 + snapshot its current certificate
  2. TRAP        import a CA:TRUE cert -> the phase1 PUT is refused (error -3)
  3. LEAF        build + import a proper leaf -> the same phase1 PUT succeeds
  4. verify      read the phase1 back + the live tunnel state
  5. rollback    PUT the phase1 fields back from the snapshot
  6. cleanup     delete the demo certs (unless --keep)

Usage:
  ./demo-cert-rotate.py                          # device 'hub2', phase1 auto-detected
  ./demo-cert-rotate.py hub1
  ./demo-cert-rotate.py --all                    # EVERY device, in parallel (coordinated)
  ./demo-cert-rotate.py all --phase1 to-branch   # same, but pin the tunnel name
  ./demo-cert-rotate.py --all --skip-trap --dry-run
  ./demo-cert-rotate.py --devices /path/devices.json --all --keep

Output is tagged per device ([hub1] ...) so parallel runs stay readable, and it
ends with a per-device summary.

Needs: openssl + python3 (stdlib only). devices.json is auto-detected in the
parent directory (fortigate-api/), or pass --devices.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)                       # fortigate-api/
DEFAULT_DEVICES = os.path.join(PARENT, "devices.json")
sys.path.insert(0, PARENT)
from fortiapi import FortiGate, FortiAPIError         # noqa: E402

# ---- pretty, thread-tagged output -----------------------------------------
_TTY = sys.stdout.isatty()
def _c(code, s): return f"\033[{code}m{s}\033[0m" if _TTY else s


class Rep:
    """Tiny per-device reporter; serialises lines through a shared lock."""
    def __init__(self, tag: str, lock: threading.Lock):
        self.tag, self.lock = tag, lock

    def _p(self, tag, msg, color=None):
        line = f"[{self.tag:8}] {tag}{msg}"
        with self.lock:
            print(_c(color, line) if color else line, flush=True)

    def hdr(self, s):  self._p("", f"== {s} ==", "1;36")
    def ok(self, s):   self._p("OK  ", s, "1;32")
    def bad(self, s):  self._p("XX  ", s, "1;31")
    def warn(self, s): self._p("!!  ", s, "1;33")
    def info(self, s): self._p("    ", s)


# ---- helpers ---------------------------------------------------------------
def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def basic_constraints(path: str) -> str:
    # -ext prints ONLY the extension, so the 'CA:' we grab cannot be a substring
    # of an unrelated line (e.g. a SHA-256 fingerprint that happens to contain 'CA:').
    r = sh(["openssl", "x509", "-in", path, "-noout", "-ext", "basicConstraints"])
    for line in r.stdout.splitlines():
        if "CA:" in line:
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
    `path` is cmdb-relative (vpn.ipsec/phase1-interface/x) or a full /api/... path."""
    try:
        return fgt._request(method, path, params=params, data=body)
    except FortiAPIError as e:
        try:
            return e.status_code, json.loads(e.body)
        except Exception:
            return e.status_code, {"_raw": e.body}


def pick_phase1(fgt: FortiGate, want: str):
    """Resolve the phase1 to rotate: the exact name if given, else the first one."""
    _, lst = api(fgt, "GET", "vpn.ipsec/phase1-interface", params={"format": "name"})
    names = [r["name"] for r in (lst.get("results") or [])]
    if want and want != "auto":
        return (want, names) if want in names else (None, names)
    return (names[0], names) if names else (None, names)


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


# ---- the per-device flow ---------------------------------------------------
def run_one(device: str, cfg: dict, args, rep: Rep) -> bool:
    vdom = cfg.get("vdom", "root")
    fgt = FortiGate(cfg["host"], token=cfg.get("token"), port=cfg.get("port", 443), vdom=vdom)
    ts = args.tag or _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    tmp = tempfile.mkdtemp(prefix=f"certdemo-{device}-")
    ca_name, leaf_name = f"demo-ca-{device}-{ts}", f"demo-leaf-{device}-{ts}"

    # ---- 1. pre-flight -----------------------------------------------------
    rep.hdr(f"1. pre-flight   {device} -> {cfg['host']}:{cfg.get('port', 443)}  vdom={vdom}")
    try:
        st = fgt.ping()
    except Exception as e:                                   # noqa: BLE001
        rep.bad(f"auth failed against {cfg['host']}: {e}")
        return False
    res = st.get("results", {})
    rep.ok(f"auth OK: {res.get('hostname')}  {st.get('version')} build {st.get('build')}")

    phase1, names = pick_phase1(fgt, args.phase1)
    if not phase1:
        rep.bad(f"phase1 '{args.phase1}' not found; available: {', '.join(names) or '(none)'}")
        return False
    st, p1 = api(fgt, "GET", f"vpn.ipsec/phase1-interface/{phase1}")
    if p1.get("status") != "success":
        rep.bad(f"cannot read phase1 '{phase1}'")
        return False
    r = p1["results"][0]
    cur = {
        "authmethod": r.get("authmethod", ""),
        "certificate": [{"name": (r.get("certificate") or [{}])[0].get("name", "")}],
        "peer": r.get("peer", ""),
        "peertype": r.get("peertype", "peer"),
        "send-cert-chain": r.get("send-cert-chain", "enable"),
    }
    rep.ok(f"phase1 '{phase1}': authmethod={cur['authmethod']} "
           f"cert={cur['certificate'][0]['name']} peer={cur['peer']} ({cur['peertype']})")
    rep.info(f"tunnel now: {tunnel_state(fgt)}")

    created = []                                             # demo certs to clean up
    try:
        # ---- 2. the CA trap ------------------------------------------------
        if not args.skip_trap:
            rep.hdr("2. TRAP       import a CA:TRUE cert and point the phase1 at it")
            ca_crt, ca_key = gen_cert(ca_name, tmp, leaf=False)
            rep.info(f"{ca_name}: openssl req -new -x509 default -> {basic_constraints(ca_crt)}")
            st, resp = install_cert(fgt, ca_name, ca_crt, ca_key)
            rep.ok(f"import: HTTP {st} status={resp.get('status')}  (FortiOS accepts a CA cert on import)")
            created.append(ca_name)
            st, resp = phase1_put(fgt, phase1, ca_name, cur["peer"], cur["peertype"])
            if resp.get("status") == "success":
                rep.warn("phase1 accepted the CA cert - unexpected (build differs?)")
            else:
                rep.bad(f"phase1 PUT refused: HTTP {st} error={resp.get('error')} status={resp.get('status')}")
                for e in resp.get("cli_error", []) or []:
                    rep.info(f"cli_error: {e}")
                rep.info("^ a CA cert is not a selectable IKE certificate -> the API cannot see it.")

        # ---- 3. the leaf ---------------------------------------------------
        rep.hdr("3. LEAF       build a proper leaf and point the phase1 at that")
        leaf_crt, leaf_key = gen_cert(leaf_name, tmp, leaf=True)
        rep.info(f"{leaf_name}: basicConstraints {basic_constraints(leaf_crt)}")
        st, resp = install_cert(fgt, leaf_name, leaf_crt, leaf_key)
        rep.ok(f"import: HTTP {st} status={resp.get('status')}")
        created.append(leaf_name)
        if args.dry_run:
            rep.warn("--dry-run: skipping the phase1 flip")
        else:
            st, resp = phase1_put(fgt, phase1, leaf_name, cur["peer"], cur["peertype"])
            if resp.get("status") == "success":
                rep.ok(f"phase1 PUT accepted: cert -> {leaf_name} (revision changed)")
            else:
                rep.bad(f"phase1 PUT refused: HTTP {st} error={resp.get('error')} {resp.get('cli_error')}")

            # ---- 4. verify -------------------------------------------------
            rep.hdr("4. verify")
            _, now = api(fgt, "GET", f"vpn.ipsec/phase1-interface/{phase1}")
            nr = now["results"][0]
            rep.ok(f"phase1 config: cert={[c['name'] for c in (nr.get('certificate') or [])]} "
                   f"peer={nr.get('peer')}")
            tstate = tunnel_state(fgt)
            rep.info(f"tunnel: {tstate}")
            if "up" not in tstate.lower():
                rep.warn("tunnel not 'up': the peer does not trust a self-signed leaf yet "
                         "(the #1 real-world rotation failure - see the doc's Step 5).")
    finally:
        # ---- 5. rollback ---------------------------------------------------
        if not args.dry_run:
            rep.hdr("5. rollback   restore the phase1 snapshot")
            st, resp = api(fgt, "PUT", f"vpn.ipsec/phase1-interface/{phase1}", cur)
            if resp.get("status") == "success":
                rep.ok(f"phase1 restored: cert={cur['certificate'][0]['name']} "
                       f"peer={cur['peer']} authmethod={cur['authmethod']}")
            else:
                rep.bad(f"rollback FAILED: HTTP {st} {resp.get('cli_error') or resp.get('error')}")
                rep.info(f"manual restore fields: {json.dumps(cur)}")
            time.sleep(5)
            rep.info(f"tunnel after rollback: {tunnel_state(fgt)}")

        # ---- 6. cleanup ----------------------------------------------------
        if created and not args.keep:
            rep.hdr("6. cleanup    delete the demo certs")
            for n in created:
                st, resp = api(fgt, "DELETE", f"vpn.certificate/local/{n}")
                (rep.ok if resp.get("status") == "success" else rep.bad)(f"delete {n}: {resp.get('status')}")
        elif created:
            rep.warn(f"--keep: left on the box: {', '.join(created)}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Demo the IPsec cert-rotation REST API using devices.json.")
    ap.add_argument("device", nargs="?", default="hub2",
                    help="key in devices.json (hub1|hub2|remote) or 'all' - default hub2")
    ap.add_argument("--all", action="store_true", help="rotate EVERY device in devices.json at once (parallel)")
    ap.add_argument("--devices", default=DEFAULT_DEVICES, help="path to devices.json")
    ap.add_argument("--phase1", default="auto",
                    help="phase1-interface to rotate, or 'auto' (default: first one on the unit)")
    ap.add_argument("--dry-run", action="store_true", help="skip the phase1 flip (certs still created)")
    ap.add_argument("--keep", action="store_true", help="keep the demo certs after the run")
    ap.add_argument("--skip-trap", action="store_true", dest="skip_trap",
                    help="skip the CA:TRUE trap step (phase 2)")
    ap.add_argument("--tag", default=None, help="suffix for the demo cert names (default: UTC timestamp)")
    args = ap.parse_args()

    if not os.path.exists(args.devices):
        print(f"no devices.json at {args.devices}")
        return 2
    devs = json.load(open(args.devices))
    keys = [k for k in devs if not k.startswith("_")]

    targets = keys if (args.all or args.device == "all") else [args.device]
    for t in targets:
        if t not in devs:
            print(f"device '{t}' not in {args.devices}; have: {keys}")
            return 2

    lock = threading.Lock()
    mode = "AT ONCE (parallel)" if len(targets) > 1 else "serially"
    print(_c("1;36", f"=== rotating {len(targets)} FortiGate(s) {mode}: {', '.join(targets)} ==="))
    t0 = time.time()
    results: dict[str, bool] = {}

    if len(targets) == 1:
        t = targets[0]
        results[t] = run_one(t, devs[t], args, Rep(t, lock))
    else:
        with ThreadPoolExecutor(max_workers=len(targets)) as ex:
            futs = {ex.submit(run_one, t, devs[t], args, Rep(t, lock)): t for t in targets}
            for f in as_completed(futs):
                t = futs[f]
                try:
                    results[t] = f.result()
                except Exception as e:                       # noqa: BLE001
                    results[t] = False
                    print(_c("1;31", f"[{t}] exception: {e}"))

    print(_c("1;36", f"\n=== summary ({time.time() - t0:.1f}s) ==="))
    for t in targets:
        print(f"  {t:8} {'OK' if results.get(t) else 'FAILED'}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
