#!/usr/bin/env python3
"""demo-cert-rotate.py - end-to-end demo of the IPsec cert-rotation REST API.

Auto-loads host / port / token / vdom from fortigate-api/devices.json (so you
never paste a token), then rotates the phase1 certificate on ONE unit - or on
EVERY unit at once (--all) for a coordinated rotation. Every phase1-interface on
a unit is rotated (a branch with to-hub1 + to-hub2 rotates both), so no tunnel is
left on the old cert.

Two modes:
  * default      : snapshot -> TRAP -> LEAF -> flip -> verify -> ROLL BACK -> cleanup
                   (the demo never leaves the unit changed)
  * --commit     : a coordinated rotation that STICKS. To keep the tunnels up it
                   issues per-unit leaves from ONE shared demo CA, installs that
                   CA + points each unit's `user peer` at it, flips every phase1,
                   waits for IKE to renegotiate, and VERIFIES every VPN is up on
                   the new cert. Undo with --restore <file>.

Steps shown every run:
  1. pre-flight  auth + read the target phase1s + snapshot their cert/peer/CA
  2. TRAP        import a CA:TRUE cert -> the phase1 PUT is refused (error -3)
  3. TRUST+LEAF  (--commit) install the shared CA + trust it + a signed leaf,
                 else a plain self-signed leaf
  4. flip        point every phase1 at the new cert
  5. verify      read the phase1s back + the live tunnel state
  6/7 rollback or commit (+ cleanup / snapshot)

Usage:
  ./demo-cert-rotate.py                            # hub2, all its phase1s
  ./demo-cert-rotate.py --all                      # all units in parallel (roll back)
  ./demo-cert-rotate.py --all --commit             # COORDINATED + keep it on all units
  ./demo-cert-rotate.py --all --commit --skip-trap # quieter
  ./demo-cert-rotate.py --restore demo-commit-<ts>.snapshot.json   # undo a commit
  ./demo-cert-rotate.py --all --phase1 to-branch   # only that tunnel, still all units

Zero-downtime rolling rotation (the one to use on a live pair):
  ./demo-cert-rotate.py --all --commit --persist-ca       # ONCE: move every unit onto a saved CA
  ./demo-cert-rotate.py --rolling --persist-ca hub1 hub2  # ROLL: re-leaf hub1, wait for its VPN to
                                                          # come back, then re-leaf hub2 - the branch
                                                          # is untouched and no tunnel drops.
  A persistent CA (test-cert-rotate/demo-ca/, gitignored) is created on the first run and reused
  after, so the peers' trust never changes and a roll only swaps a leaf = no outage. Rotating a hub
  and the branch together on a NEW CA (plain --all --commit) DOES blip both tunnels - that is the
  coordinated cutover, not the rolling one.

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


# ---- openssl + API helpers -------------------------------------------------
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
    """Self-signed cert. leaf=False reproduces the `openssl req -new -x509`
    default (CA:TRUE, no keyUsage) = the trap; leaf=True is IKE-usable."""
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


def gen_ca(name: str, target: str):
    crt = os.path.join(target, name + ".crt")
    key = os.path.join(target, name + ".key")
    r = sh(["openssl", "req", "-new", "-x509", "-nodes", "-newkey", "rsa:2048",
            "-keyout", key, "-out", crt, "-days", "365", "-subj", f"/C=MY/O=Demo/CN={name}",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign"])
    if not os.path.exists(crt):
        raise SystemExit("openssl CA failed:\n" + r.stderr)
    return crt, key


def load_or_create_ca(ca_dir: str, name: str):
    """A PERSISTENT demo CA: created once, reused forever. Because the peers keep
    trusting this one CA, later rotations only swap a unit's *leaf* - the peer trust
    never changes, so a rolling rotation keeps every tunnel up (zero downtime).
    Returns (crt, key, created)."""
    os.makedirs(ca_dir, exist_ok=True)
    crt, key = os.path.join(ca_dir, name + ".crt"), os.path.join(ca_dir, name + ".key")
    if os.path.exists(crt) and os.path.exists(key):
        return crt, key, False
    crt, key = gen_ca(name, ca_dir)
    return crt, key, True


def gen_leaf_signed(target: str, name: str, ca_crt: str, ca_key: str):
    """A leaf (CA:FALSE) issued by the shared demo CA -> chains when the peer
    verifies it, so a coordinated rotation keeps the tunnels up."""
    crt, key = os.path.join(target, name + ".crt"), os.path.join(target, name + ".key")
    csr, ext = os.path.join(target, name + ".csr"), os.path.join(target, name + ".ext")
    open(ext, "w").write("basicConstraints=critical,CA:FALSE\n"
                         "keyUsage=critical,digitalSignature,keyEncipherment\n"
                         "extendedKeyUsage=serverAuth,clientAuth\n")
    sh(["openssl", "genrsa", "-out", key, "2048"])
    sh(["openssl", "req", "-new", "-key", key, "-out", csr, "-subj", f"/C=MY/O=Demo/CN={name}"])
    r = sh(["openssl", "x509", "-req", "-in", csr, "-CA", ca_crt, "-CAkey", ca_key,
            "-CAcreateserial", "-out", crt, "-days", "365", "-sha256", "-extfile", ext])
    if not os.path.exists(crt):
        raise SystemExit("openssl leaf-sign failed:\n" + r.stderr)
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


def pick_phase1s(fgt: FortiGate, want: str):
    """Resolve the phase1 interfaces to rotate: the exact name if given, else ALL
    of them (a branch has to-hub1 + to-hub2 - both must move together)."""
    _, lst = api(fgt, "GET", "vpn.ipsec/phase1-interface", params={"format": "name"})
    names = [r["name"] for r in (lst.get("results") or [])]
    if want and want != "auto":
        return ([want], names) if want in names else ([], names)
    return (names, names)


def install_cert(fgt: FortiGate, name: str, crt: str, key: str):
    body = {"name": name, "range": "vdom",
            "certificate": open(crt).read(), "private-key": open(key).read()}
    st, resp = api(fgt, "POST", "vpn.certificate/local", body)
    if resp.get("error") in (-5, -23):               # name taken -> rotate in place
        st, resp = api(fgt, "PUT", f"vpn.certificate/local/{name}",
                       {"certificate": open(crt).read(), "private-key": open(key).read()})
    return st, resp


def install_ca(fgt: FortiGate, name: str, ca_crt: str):
    body = {"name": name, "range": "vdom", "ca": open(ca_crt).read()}
    st, resp = api(fgt, "POST", "vpn.certificate/ca", body)
    if resp.get("error") in (-5, -23):
        st, resp = api(fgt, "PUT", f"vpn.certificate/ca/{name}", {"ca": open(ca_crt).read()})
    return st, resp


def get_peer_ca(fgt: FortiGate, peer: str):
    st, r = api(fgt, "GET", f"user/peer/{peer}")
    if r.get("status") == "success" and r.get("results"):
        return r["results"][0].get("ca", "")
    return None


def set_peer_ca(fgt: FortiGate, peer: str, ca: str):
    return api(fgt, "PUT", f"user/peer/{peer}", {"ca": ca})


def phase1_put(fgt: FortiGate, phase1: str, cert: str, peer: str, peertype: str):
    body = {"authmethod": "signature", "certificate": [{"name": cert}],
            "peer": peer, "peertype": peertype or "peer", "send-cert-chain": "enable"}
    return api(fgt, "PUT", f"vpn.ipsec/phase1-interface/{phase1}", body)


def phase1_cert(fgt: FortiGate, phase1: str) -> str:
    _, r = api(fgt, "GET", f"vpn.ipsec/phase1-interface/{phase1}")
    if r.get("status") == "success" and r.get("results"):
        return ", ".join(c["name"] for c in (r["results"][0].get("certificate") or []))
    return "?"


def tunnel_state(fgt: FortiGate) -> str:
    _, d = api(fgt, "GET", "/api/v2/monitor/vpn/ipsec")
    out = []
    for t in d.get("results", []) or []:
        pids = ", ".join(f"{p.get('p2name')}={p.get('status')}" for p in t.get("proxyid", []))
        out.append(f"{t.get('name')}[{pids}]")
    return "; ".join(out) or "(no tunnels)"


def tunnels_up(fgt: FortiGate) -> bool:
    st = tunnel_state(fgt)
    return "up" in st.lower() and "down" not in st.lower()


# ---- the per-device flow ---------------------------------------------------
def run_one(device: str, cfg: dict, args, rep: Rep, trust: dict | None):
    """Returns {ok, phase1, cert, tunnel, up, restore}. `trust` is the shared CA
    (for --commit); None => self-signed leaf + rollback."""
    vdom = cfg.get("vdom", "root")
    fgt = FortiGate(cfg["host"], token=cfg.get("token"), port=cfg.get("port", 443), vdom=vdom)
    tmp = tempfile.mkdtemp(prefix=f"certdemo-{device}-")
    trap_name = f"demo-trapca-{device}-{args.ts}"
    leaf_name = f"demo-leaf-{device}-{args.ts}"

    # ---- 1. pre-flight -----------------------------------------------------
    rep.hdr(f"1. pre-flight   {device} -> {cfg['host']}:{cfg.get('port', 443)}  vdom={vdom}")
    try:
        st = fgt.ping()
    except Exception as e:                                   # noqa: BLE001
        rep.bad(f"auth failed against {cfg['host']}: {e}")
        return {"ok": False}
    res = st.get("results", {})
    rep.ok(f"auth OK: {res.get('hostname')}  {st.get('version')} build {st.get('build')}")

    phase1s, names = pick_phase1s(fgt, args.phase1)
    if not phase1s:
        rep.bad(f"no phase1 to rotate (wanted '{args.phase1}'); available: {', '.join(names) or '(none)'}")
        return {"ok": False}

    snaps, peer, peer_ca = [], "", None
    for p in phase1s:
        st, p1 = api(fgt, "GET", f"vpn.ipsec/phase1-interface/{p}")
        if p1.get("status") != "success":
            rep.bad(f"cannot read phase1 '{p}'")
            return {"ok": False}
        r = p1["results"][0]
        snaps.append({"phase1": p, "fields": {
            "authmethod": r.get("authmethod", ""),
            "certificate": [{"name": (r.get("certificate") or [{}])[0].get("name", "")}],
            "peer": r.get("peer", ""), "peertype": r.get("peertype", "peer"),
            "send-cert-chain": r.get("send-cert-chain", "enable")}})
        if r.get("peer") and not peer:
            peer, peer_ca = r["peer"], get_peer_ca(fgt, r["peer"])
    rep.ok(f"rotating {len(snaps)} phase1(s): " +
           ", ".join(f"{s['phase1']}[{s['fields']['certificate'][0]['name']}]" for s in snaps))
    if peer:
        rep.info(f"peer '{peer}' trusts ca={peer_ca or '(none)'}")
    rep.info(f"tunnel now: {tunnel_state(fgt)}")

    local_certs, ca_certs = [], []                           # for cleanup / restore
    res_out = {"ok": True, "phase1": ", ".join(phase1s), "cert": snaps[0]["fields"]["certificate"][0]["name"],
               "tunnel": tunnel_state(fgt), "up": tunnels_up(fgt)}
    try:
        # ---- 2. the CA trap (on the first phase1) --------------------------
        if not args.skip_trap:
            rep.hdr("2. TRAP       import a CA:TRUE cert and point a phase1 at it")
            t_crt, t_key = gen_cert(trap_name, tmp, leaf=False)
            rep.info(f"{trap_name}: openssl req -new -x509 default -> {basic_constraints(t_crt)}")
            st, resp = install_cert(fgt, trap_name, t_crt, t_key)
            rep.ok(f"import: HTTP {st} status={resp.get('status')}  (FortiOS accepts a CA cert on import)")
            local_certs.append(trap_name)
            st, resp = phase1_put(fgt, snaps[0]["phase1"], trap_name, peer, snaps[0]["fields"]["peertype"])
            if resp.get("status") == "success":
                rep.warn("phase1 accepted the CA cert - unexpected (build differs?)")
            else:
                rep.bad(f"phase1 PUT refused: HTTP {st} error={resp.get('error')} status={resp.get('status')}")
                for e in resp.get("cli_error", []) or []:
                    rep.info(f"cli_error: {e}")
                rep.info("^ a CA cert is not a selectable IKE certificate -> the API cannot see it.")
            api(fgt, "DELETE", f"vpn.certificate/local/{trap_name}")   # throw the trap cert away
            local_certs.remove(trap_name)

        # ---- 3. trust + leaf ----------------------------------------------
        if trust:
            rep.hdr("3. TRUST      install the shared CA, trust it, sign a leaf from it")
            st, resp = install_ca(fgt, trust["name"], trust["crt"])
            if resp.get("status") != "success":
                rep.bad(f"CA install failed: HTTP {st} {resp.get('cli_error') or resp.get('error')}")
                return res_out
            ca_certs.append(trust["name"])
            rep.ok(f"installed CA '{trust['name']}' into the local CA store")
            if peer:
                set_peer_ca(fgt, peer, trust["name"])
                rep.ok(f"peer '{peer}' now trusts ca='{trust['name']}'")
            leaf_crt, leaf_key = gen_leaf_signed(tmp, leaf_name, trust["crt"], trust["key"])
            rep.info(f"{leaf_name}: {basic_constraints(leaf_crt)}, issued by {trust['name']}")
        else:
            rep.hdr("3. LEAF       build a self-signed leaf")
            leaf_crt, leaf_key = gen_cert(leaf_name, tmp, leaf=True)
            rep.info(f"{leaf_name}: basicConstraints {basic_constraints(leaf_crt)}")

        st, resp = install_cert(fgt, leaf_name, leaf_crt, leaf_key)
        rep.ok(f"import leaf: HTTP {st} status={resp.get('status')}")
        local_certs.append(leaf_name)

        # ---- 4. flip every phase1 -----------------------------------------
        if args.dry_run:
            rep.warn("--dry-run: skipping the phase1 flip")
        else:
            rep.hdr(f"4. FLIP       point {len(snaps)} phase1(s) at the new cert")
            for s in snaps:
                st, resp = phase1_put(fgt, s["phase1"], leaf_name, s["fields"]["peer"], s["fields"]["peertype"])
                (rep.ok if resp.get("status") == "success" else rep.bad)(
                    f"{s['phase1']} -> {leaf_name}" +
                    ("" if resp.get("status") == "success" else f"  ({resp.get('cli_error') or resp.get('error')})"))

            # ---- 5. verify (poll until IKE renegotiates) -------------------
            rep.hdr(f"5. verify     (waiting up to {args.settle}s for IKE)")
            deadline = time.time() + args.settle
            while time.time() < deadline and not tunnels_up(fgt):
                time.sleep(2)
            res_out["cert"] = ", ".join(phase1_cert(fgt, s["phase1"]) for s in snaps)
            res_out["tunnel"] = tunnel_state(fgt)
            res_out["up"] = tunnels_up(fgt)
            (rep.ok if res_out["up"] else rep.warn)(
                f"certs={res_out['cert']}  tunnels: {res_out['tunnel']}")
    finally:
        if args.commit:
            rep.hdr(f"6. commit     KEEPING the new cert on {len(phase1s)} phase1(s)")
            rep.ok(f"phase1(s) now authenticate with {leaf_name}")
        else:
            if not args.dry_run:
                rep.hdr("6. rollback   restore the phase1 + peer CA snapshot")
                if peer and peer_ca is not None:
                    set_peer_ca(fgt, peer, peer_ca)
                for s in snaps:
                    api(fgt, "PUT", f"vpn.ipsec/phase1-interface/{s['phase1']}", s["fields"])
                rep.ok(f"restored {len(snaps)} phase1(s) + peer ca={peer_ca}")
                time.sleep(3)
            if not args.keep:
                rep.hdr("7. cleanup    delete the demo certs")
                for n in local_certs:
                    api(fgt, "DELETE", f"vpn.certificate/local/{n}")
                for n in ca_certs:
                    api(fgt, "DELETE", f"vpn.certificate/ca/{n}")
                rep.ok(f"removed {len(local_certs) + len(ca_certs)} demo cert(s)")
            local_certs, ca_certs = [], []

    res_out["restore"] = {"phase1s": snaps, "peer": peer, "peer_ca": peer_ca,
                          "local_certs": local_certs, "ca_certs": ca_certs}
    return res_out


def do_restore(args) -> int:
    snap = json.load(open(args.restore))
    devs = json.load(open(args.devices))
    lock = threading.Lock()
    rc = 0
    print(_c("1;36", f"=== restoring from {args.restore} ==="))
    for dev, info in snap.get("devices", {}).items():
        cfg = devs.get(dev)
        rep = Rep(dev, lock)
        if not cfg:
            rep.bad("device not in devices.json - skipped"); rc = 1; continue
        fgt = FortiGate(cfg["host"], token=cfg.get("token"),
                        port=cfg.get("port", 443), vdom=cfg.get("vdom", "root"))
        if info.get("peer") and info.get("peer_ca") is not None:
            set_peer_ca(fgt, info["peer"], info["peer_ca"])
            rep.ok(f"peer '{info['peer']}' ca -> {info['peer_ca']}")
        for s in info.get("phase1s", []):
            st, resp = api(fgt, "PUT", f"vpn.ipsec/phase1-interface/{s['phase1']}", s["fields"])
            (rep.ok if resp.get("status") == "success" else rep.bad)(
                f"phase1 '{s['phase1']}' -> {s['fields']['certificate'][0]['name']}")
        for n in info.get("local_certs", []):
            api(fgt, "DELETE", f"vpn.certificate/local/{n}")
        for n in info.get("ca_certs", []):
            api(fgt, "DELETE", f"vpn.certificate/ca/{n}")
        time.sleep(3)
        rep.info(f"tunnel: {tunnel_state(fgt)}")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description="Demo the IPsec cert-rotation REST API using devices.json.")
    ap.add_argument("device", nargs="*",
                    help="key(s) in devices.json (e.g. 'hub1 hub2 remote'); default 'hub2', or use --all")
    ap.add_argument("--all", action="store_true", help="rotate EVERY device in devices.json (parallel unless --rolling)")
    ap.add_argument("--devices", default=DEFAULT_DEVICES, help="path to devices.json")
    ap.add_argument("--phase1", default="auto",
                    help="phase1-interface name, or 'auto' (default: ALL phase1s on each unit)")
    ap.add_argument("--commit", action="store_true",
                    help="KEEP the rotation (all VPNs end on the new cert); sets up a shared CA so the "
                         "tunnels stay up. Writes a restore snapshot. Use with --all for a coordinated run.")
    ap.add_argument("--rolling", action="store_true",
                    help="rotate the targets ONE AT A TIME, waiting for each unit's VPN to come back up "
                         "before touching the next (implies --commit). Pair with --persist-ca for a "
                         "leaf-only roll that keeps every tunnel up.")
    ap.add_argument("--persist-ca", action="store_true", dest="persist_ca",
                    help="create/reuse a PERSISTENT demo CA under test-cert-rotate/demo-ca/. Once every "
                         "unit trusts it, later runs only swap leaves -> zero-downtime rolling rotations.")
    ap.add_argument("--restore", metavar="SNAPSHOT", help="undo a --commit run from its snapshot file")
    ap.add_argument("--dry-run", action="store_true", help="skip the phase1 flip (certs still created)")
    ap.add_argument("--keep", action="store_true", help="keep the demo certs after the run")
    ap.add_argument("--skip-trap", action="store_true", dest="skip_trap",
                    help="skip the CA:TRUE trap step (phase 2)")
    ap.add_argument("--settle", type=int, default=30, help="max seconds to wait for IKE to renegotiate (default 30)")
    ap.add_argument("--tag", default=None, help="suffix for the demo cert names (default: UTC timestamp)")
    args = ap.parse_args()
    args.commit = args.commit or args.rolling          # a rolling run always keeps the new cert

    if not os.path.exists(args.devices):
        print(f"no devices.json at {args.devices}")
        return 2
    if args.restore:
        return do_restore(args)

    devs = json.load(open(args.devices))
    keys = [k for k in devs if not k.startswith("_")]
    if args.all or args.device == ["all"]:
        targets = keys
    elif args.device:
        targets = args.device
    else:
        targets = ["hub2"]
    for t in targets:
        if t not in devs:
            print(f"device '{t}' not in {args.devices}; have: {keys}")
            return 2

    args.ts = args.tag or _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    trust = None
    if args.persist_ca or args.rolling:
        # One CA, kept forever: peers trust it once, so later runs only swap a
        # unit's leaf and the trust (and the tunnel) never changes.
        ca_dir = os.path.join(HERE, "demo-ca")
        ca_crt, ca_key, created = load_or_create_ca(ca_dir, "demo-rotation-ca")
        trust = {"name": "demo-rotation-ca", "crt": ca_crt, "key": ca_key}
        print(_c("1;36", f"persistent CA 'demo-rotation-ca' {'CREATED' if created else 'reused'}  ({ca_dir})"))
    elif args.commit:
        tmp_root = tempfile.mkdtemp(prefix="certdemo-ca-")
        ca_name = f"demo-trustca-{args.ts}"
        ca_crt, ca_key = gen_ca(ca_name, tmp_root)
        trust = {"name": ca_name, "crt": ca_crt, "key": ca_key}

    lock = threading.Lock()
    if args.rolling:
        mode = "ONE AT A TIME (rolling)"
    elif len(targets) > 1:
        mode = "AT ONCE (parallel)"
    else:
        mode = "serially"
    verb = "COMMIT" if args.commit else "rotate"
    print(_c("1;36", f"=== {verb} {len(targets)} FortiGate(s) {mode}: {', '.join(targets)} ==="))
    t0 = time.time()
    results: dict[str, dict] = {}

    if args.rolling:
        for i, t in enumerate(targets):
            results[t] = run_one(t, devs[t], args, Rep(t, lock), trust)
            r = results[t]
            if r.get("up"):
                tail = " - waiting for the VPN before the next unit" if i + 1 < len(targets) else " - done"
                print(_c("1;32", f"\n>>> {t}: VPN UP on the new cert{tail}"))
            else:
                print(_c("1;33", f"\n>>> {t}: VPN NOT UP on the new cert - stopping the roll"))
                break
    elif len(targets) == 1:
        t = targets[0]
        results[t] = run_one(t, devs[t], args, Rep(t, lock), trust)
    else:
        with ThreadPoolExecutor(max_workers=len(targets)) as ex:
            futs = {ex.submit(run_one, t, devs[t], args, Rep(t, lock), trust): t for t in targets}
            for f in as_completed(futs):
                t = futs[f]
                try:
                    results[t] = f.result()
                except Exception as e:                       # noqa: BLE001
                    results[t] = {"ok": False}
                    print(_c("1;31", f"[{t}] exception: {e}"))

    # ---- final report ------------------------------------------------------
    print(_c("1;36", f"\n=== summary ({time.time() - t0:.1f}s) ==="))
    for t in targets:
        r = results.get(t) or {"ok": False}
        if args.commit and not args.dry_run:
            print(f"  {t:8} {'OK' if r.get('ok') else 'FAILED':7} cert={r.get('cert', '?'):<34} "
                  f"tunnel={r.get('tunnel', '?')}  [{'VPN UP' if r.get('up') else 'VPN NOT UP'}]")
        else:
            print(f"  {t:8} {'OK' if r.get('ok') else 'FAILED'}")

    if args.commit and not args.dry_run:
        snap = {"ts": args.ts, "devices": {t: (results.get(t) or {}).get("restore", {}) for t in targets}}
        path = os.path.join(os.getcwd(), f"demo-commit-{args.ts}.snapshot.json")
        with open(path, "w") as fh:
            json.dump(snap, fh, indent=2)
        up = [t for t in targets if (results.get(t) or {}).get("up")]
        print(_c("1;32" if len(up) == len(targets) else "1;33",
                 f"\nVPNs up on the new cert: {len(up)}/{len(targets)}"
                 f"  |  new cert = demo-leaf-<unit>-{args.ts}"))
        print(f"  undo with:  $0 --restore {path}")

    return 0 if all((results.get(t) or {}).get("ok") for t in targets) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
