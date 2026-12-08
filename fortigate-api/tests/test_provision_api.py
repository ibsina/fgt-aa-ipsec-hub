#!/usr/bin/env python3
"""Verify provision_fgt_api.py builds and pushes valid CMDB objects (vs the mock).

Checks that a hub doc and the remote doc apply cleanly and land the expected
objects (phase1/phase2 tunnels, tunnel interfaces, policies, BGP singleton).

Run:  python3 tests/test_provision_api.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_fortiapi import start_server  # noqa: E402
from fortiapi import FortiGate  # noqa: E402
import fgt_apply  # noqa: E402
import provision_fgt_api as P  # noqa: E402

TOKEN = "test-token-123"


def run():
    srv, port = start_server()
    fgt = FortiGate("127.0.0.1", token=TOKEN, port=port, vdom="root", verify=False)
    checks = []

    # --- hub --------------------------------------------------------------
    doc = P.hub_doc("1.2.3.4", P.H1_LOCAL, P.H1_PEER)
    s = fgt_apply.apply_doc(fgt, doc)
    assert s["errors"] == 0 and s["created"] == 5, s
    p1 = fgt.get("vpn.ipsec/phase1-interface", name="to-branch")
    assert p1["remote-gw"] == "1.2.3.4" and p1["psksecret"] == P.PSK, p1
    p2 = fgt.get("vpn.ipsec/phase2-interface", name="to-branch")
    assert p2["phase1name"] == "to-branch", p2
    iface = fgt.get("system/interface", name="to-branch")
    assert iface["ip"] == f"{P.H1_LOCAL} 255.255.255.255", iface
    pol = fgt.get("firewall/policy", name="10")
    assert pol["srcintf"] == [{"name": "to-branch"}], pol
    checks.append(f"hub doc created {s['created']} objects")

    # BGP: top-level timers + the branch neighbor via nested endpoints
    P.apply_bgp(fgt, P.hub_bgp(P.H1_PEER), dry_run=False)
    checks.append("hub BGP applied (top fields + neighbor nested)")

    # idempotent re-apply
    s2 = fgt_apply.apply_doc(fgt, doc)
    assert s2["created"] == 0 and s2["unchanged"] == 5, s2
    checks.append("hub re-apply is a no-op")

    # --- remote -----------------------------------------------------------
    rdoc = P.remote_doc("1.2.3.4", "5.6.7.8", "172.16.0.5")
    rs = fgt_apply.apply_doc(fgt, rdoc)
    assert rs["errors"] == 0, rs
    h1 = fgt.get("vpn.ipsec/phase1-interface", name="to-hub1")
    h2 = fgt.get("vpn.ipsec/phase1-interface", name="to-hub2")
    assert h1["remote-gw"] == "1.2.3.4" and h2["remote-gw"] == "5.6.7.8", (h1, h2)
    checks.append(f"remote doc created {rs['created']} objects")
    bgp = P.remote_bgp("172.16.0.5")
    assert bgp["top"]["as"] == P.REMOTE_ASN and len(bgp["neighbors"]) == 2, bgp
    assert bgp["redistribute"] == [{"name": "connected", "status": "enable"}], bgp
    checks.append("remote BGP: AS + 2 neighbors + redistribute connected")

    # --- VIP docs ---------------------------------------------------------
    vs = fgt_apply.apply_doc(fgt, P.hub_vip_doc())
    assert vs["errors"] == 0 and vs["created"] == 4, vs
    checks.append("hub VIP doc (2 VIPs + 2 NAT policies) ok")

    srv.shutdown()
    print("PASS - API provisioner objects:")
    for c in checks:
        print("  ✓", c)


if __name__ == "__main__":
    run()
