#!/usr/bin/env python3
"""provision_fgt_api.py - push the site-to-site IPsec + eBGP config to the three
FortiGates over the FortiOS REST API (no SSH/CLI).

This is the API replacement for the SSH-based provision_fgt.py. It builds the
same topology but expresses every object as CMDB JSON and applies it idempotently:

  - Hub FGT1 (AS 7115) <-- IPsec 169.254.1.0/30 --> Remote FGT (AS 65010)
  - Hub FGT2 (AS 7116) <-- IPsec 169.254.1.4/30 --> Remote FGT (AS 65010)
  - Hub FGTs run GRE + eBGP (AS 64512) to the TGW (already in cloud-init).

Prerequisite (one-time): each FortiGate needs a REST API token. If it only has an
SSH-key admin, create one with `python3 tools/fgt_api_user.py <host>` first, then
record it in devices.json. This script itself never uses SSH.

Usage:
    python3 provision_fgt_api.py                 # apply to all devices.json hosts
    python3 provision_fgt_api.py --devices devices.json --dry-run
    python3 provision_fgt_api.py --only hub1
Reads terraform outputs (FGTPublicIP, FGTPublicIP2, RemoteFGTIP, RemoteUbuntuPrivateIP)
for the peer public IPs.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from fortiapi import FortiAPIError, FortiGate
import fgt_apply

DIR = Path(__file__).resolve().parent
PARENT = DIR.parent  # fgt-aa-ipsec-hub project dir (has terraform.tfstate)
PSK = "Fortinet_IPsec_2026!"
REMOTE_ASN, HUB1_ASN, HUB2_ASN, TGW_ASN = 65010, 7115, 7116, 64512
H1_LOCAL, H1_PEER = "169.254.1.1", "169.254.1.2"
H2_LOCAL, H2_PEER = "169.254.1.5", "169.254.1.6"


def tf_outputs():
    out = subprocess.check_output(["terraform", "output", "-json"], cwd=PARENT)
    return json.loads(out)


def load_devices(path):
    p = Path(path)
    if not p.exists():
        sys.exit(f"{path} not found - copy devices.example.json and fill in tokens")
    return json.loads(p.read_text())


def client(dev):
    return FortiGate(host=dev["host"], token=dev.get("token"),
                     username=dev.get("username"), password=dev.get("password"),
                     port=dev.get("port", 443), vdom=dev.get("vdom", "root"),
                     verify=dev.get("verify", False))


def tunnel_iface(name, local, peer):
    return {"name": name, "ip": f"{local} 255.255.255.255",
            "remote-ip": f"{peer} 255.255.255.255"}


def hub_doc(remote_eip, local, peer):
    """CMDB objects for one hub FortiGate."""
    return {
        "vdom": "root",
        "objects": [
            {"path": "vpn.ipsec/phase1-interface", "items": [{
                "name": "to-branch", "interface": "port1", "type": "static",
                "net-device": "enable", "remote-gw": remote_eip, "psksecret": PSK,
                "proposal": "aes256-sha256", "dpd": "on-demand",
                "dpd-retrycount": 2, "dpd-retryinterval": 2}]},
            {"path": "vpn.ipsec/phase2-interface", "items": [{
                "name": "to-branch", "phase1name": "to-branch",
                "proposal": "aes256-sha256"}]},
            {"path": "system/interface", "items": [tunnel_iface("to-branch", local, peer)]},
            {"path": "firewall/policy", "key": "policyid", "items": [
                {"policyid": 10, "name": "remote-to-transit", "srcintf": [{"name": "to-branch"}],
                 "dstintf": [{"name": "tgwc"}], "action": "accept", "srcaddr": [{"name": "all"}],
                 "dstaddr": [{"name": "all"}], "schedule": "always", "service": [{"name": "ALL"}]},
                {"policyid": 11, "name": "transit-to-remote", "srcintf": [{"name": "tgwc"}],
                 "dstintf": [{"name": "to-branch"}], "action": "accept", "srcaddr": [{"name": "all"}],
                 "dstaddr": [{"name": "all"}], "schedule": "always", "service": [{"name": "ALL"}]}]},
        ],
    }


def hub_bgp(peer):
    # Top-level scalar fields only; the neighbor goes via the nested endpoint so
    # we don't replace the whole neighbor table (which also holds the TGW peer).
    # ebgp-multipath: load-share the branch prefixes across the two A/A hubs (ECMP).
    return {"top": {"keepalive-timer": 3, "holdtime-timer": 9,
                    "ebgp-multipath": "enable"},
            "neighbors": [{"ip": peer, "remote-as": REMOTE_ASN}],
            "redistribute": []}


def hub_vip_doc():
    return {"vdom": "root", "objects": [
        {"path": "firewall/vip", "items": [
            {"name": "app1-ubuntu-ssh", "extip": "0.0.0.0", "extintf": "port1",
             "portforward": "enable", "mappedip": [{"range": "192.168.50.200"}],
             "extport": "2222", "mappedport": "22"},
            {"name": "app2-ubuntu-ssh", "extip": "0.0.0.0", "extintf": "port1",
             "portforward": "enable", "mappedip": [{"range": "192.168.100.200"}],
             "extport": "2223", "mappedport": "22"}]},
        {"path": "firewall/policy", "key": "policyid", "items": [
            {"policyid": 20, "name": "vip-app1-ssh", "srcintf": [{"name": "port1"}],
             "dstintf": [{"name": "tgwc"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "app1-ubuntu-ssh"}], "schedule": "always",
             "service": [{"name": "ALL"}], "nat": "enable"},
            {"policyid": 21, "name": "vip-app2-ssh", "srcintf": [{"name": "port1"}],
             "dstintf": [{"name": "tgwc"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "app2-ubuntu-ssh"}], "schedule": "always",
             "service": [{"name": "ALL"}], "nat": "enable"}]},
    ]}


def remote_doc(hub1_eip, hub2_eip, remote_ip):
    return {"vdom": "root", "objects": [
        {"path": "vpn.ipsec/phase1-interface", "items": [
            {"name": "to-hub1", "interface": "port1", "type": "static", "net-device": "enable",
             "remote-gw": hub1_eip, "psksecret": PSK, "proposal": "aes256-sha256",
             "dpd": "on-demand", "dpd-retrycount": 2, "dpd-retryinterval": 2},
            {"name": "to-hub2", "interface": "port1", "type": "static", "net-device": "enable",
             "remote-gw": hub2_eip, "psksecret": PSK, "proposal": "aes256-sha256",
             "dpd": "on-demand", "dpd-retrycount": 2, "dpd-retryinterval": 2}]},
        {"path": "vpn.ipsec/phase2-interface", "items": [
            {"name": "to-hub1", "phase1name": "to-hub1", "proposal": "aes256-sha256"},
            {"name": "to-hub2", "phase1name": "to-hub2", "proposal": "aes256-sha256"}]},
        {"path": "system/interface", "items": [
            tunnel_iface("to-hub1", H1_PEER, H1_LOCAL),
            tunnel_iface("to-hub2", H2_PEER, H2_LOCAL)]},
        {"path": "firewall/policy", "key": "policyid", "items": [
            {"policyid": 10, "name": "hub1-to-lan", "srcintf": [{"name": "to-hub1"}],
             "dstintf": [{"name": "port2"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "all"}], "schedule": "always", "service": [{"name": "ALL"}]},
            {"policyid": 11, "name": "lan-to-hub1", "srcintf": [{"name": "port2"}],
             "dstintf": [{"name": "to-hub1"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "all"}], "schedule": "always", "service": [{"name": "ALL"}]},
            {"policyid": 12, "name": "hub2-to-lan", "srcintf": [{"name": "to-hub2"}],
             "dstintf": [{"name": "port2"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "all"}], "schedule": "always", "service": [{"name": "ALL"}]},
            {"policyid": 13, "name": "lan-to-hub2", "srcintf": [{"name": "port2"}],
             "dstintf": [{"name": "to-hub2"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "all"}], "schedule": "always", "service": [{"name": "ALL"}]}]},
    ]}


def remote_bgp(remote_ip):
    return {"top": {"as": REMOTE_ASN, "router-id": remote_ip,
                    "keepalive-timer": 3, "holdtime-timer": 9,
                    "ebgp-multipath": "enable"},
            "neighbors": [{"ip": H1_LOCAL, "remote-as": HUB1_ASN},
                          {"ip": H2_LOCAL, "remote-as": HUB2_ASN}],
            "redistribute": [{"name": "connected", "status": "enable"}]}


def remote_vip_doc():
    return {"vdom": "root", "objects": [
        {"path": "firewall/vip", "items": [
            {"name": "remote-ubuntu-ssh", "extip": "0.0.0.0", "extintf": "port1",
             "portforward": "enable", "mappedip": [{"range": "172.16.0.100"}],
             "extport": "2222", "mappedport": "22"}]},
        {"path": "firewall/policy", "key": "policyid", "items": [
            {"policyid": 20, "name": "vip-remote-ubuntu-ssh", "srcintf": [{"name": "port1"}],
             "dstintf": [{"name": "port2"}], "action": "accept", "srcaddr": [{"name": "all"}],
             "dstaddr": [{"name": "remote-ubuntu-ssh"}], "schedule": "always",
             "service": [{"name": "ALL"}], "nat": "enable"}]},
    ]}


def set_singleton(fgt, path, obj, dry_run):
    """Update a non-table object's scalar fields (e.g. router/bgp) via PUT, only if
    they differ. FortiOS PUT is a partial update, so unspecified fields are kept."""
    try:
        live = fgt.get(path)
    except FortiAPIError:
        live = None
    if live is not None and not fgt_apply.subset_changed(live, obj):
        print(f"  = {path} unchanged")
        return
    print(f"  ~ set {path}")
    if not dry_run:
        fgt._request("PUT", path, data=obj)


def set_nested_item(fgt, table, key, item, dry_run):
    """Idempotently set ONE item in a nested table via its item endpoint, e.g.
    PUT /api/v2/cmdb/router/bgp/neighbor/<ip>. Using the item endpoint preserves
    sibling entries (like the TGW BGP peer) instead of replacing the whole table."""
    try:
        live = fgt.get(table, name=key)
    except FortiAPIError:
        live = None
    if live is not None and not fgt_apply.subset_changed(live, item):
        print(f"  = {table}/{key} unchanged")
        return
    if live is None:
        print(f"  + create {table}/{key}")
        if not dry_run:
            fgt.create(table, item)
    else:
        print(f"  ~ update {table}/{key}")
        if not dry_run:
            fgt.update(table, key, item)


def apply_bgp(fgt, spec, dry_run):
    """Apply a BGP spec {top, neighbors, redistribute} without clobbering peers."""
    if spec.get("top"):
        set_singleton(fgt, "router/bgp", spec["top"], dry_run)
    for nb in spec.get("neighbors", []):
        set_nested_item(fgt, "router/bgp/neighbor", nb["ip"], nb, dry_run)
    for rd in spec.get("redistribute", []):
        set_nested_item(fgt, "router/bgp/redistribute", rd["name"], rd, dry_run)


def apply(fgt, label, docs, singles, dry_run):
    print(f"\n===== {label} ({fgt.host}) =====")
    total = {"created": 0, "updated": 0, "unchanged": 0, "errors": 0}
    for doc in docs:
        s = fgt_apply.apply_doc(fgt, doc, dry_run=dry_run)
        for k in total:
            total[k] += s[k]
    for kind, spec in singles:
        if kind == "bgp":
            apply_bgp(fgt, spec, dry_run)
    print(f"  [{label}] " + ", ".join(f"{k}={v}" for k, v in total.items()))
    return total


def verify(fgt, label):
    print(f"\n----- verify {label} ({fgt.host}) -----")
    try:
        _, ipsec = fgt._request("GET", "/api/v2/monitor/vpn/ipsec")
        for t in ipsec.get("results", []):
            print(f"  ipsec {t.get('name')}: {t.get('status') or t.get('proxyid')}")
    except FortiAPIError as e:
        print(f"  ipsec status unavailable: {e.status_code}")
    try:
        _, bgp = fgt._request("GET", "/api/v2/monitor/router/bgp/neighbors")
        for n in bgp.get("results", []):
            print(f"  bgp {n.get('neighbor') or n.get('ip')}: state={n.get('state') or n.get('remote_as')}")
    except FortiAPIError as e:
        print(f"  bgp status unavailable: {e.status_code}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--devices", default=str(DIR / "devices.json"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", choices=["hub1", "hub2", "remote"])
    args = ap.parse_args()

    o = tf_outputs()
    hub1_eip = o["FGTPublicIP"]["value"]
    hub2_eip = o["FGTPublicIP2"]["value"]
    rem_eip = o["RemoteFGTIP"]["value"]
    rem_ip = o["RemoteUbuntuPrivateIP"]["value"]
    print(f"hub1={hub1_eip} hub2={hub2_eip} remote={rem_eip} (remote router-id {rem_ip})")

    devs = load_devices(args.devices)
    targets = {
        "hub1": (hub_doc(rem_eip, H1_LOCAL, H1_PEER), hub_vip_doc(), [("bgp", hub_bgp(H1_PEER))]),
        "hub2": (hub_doc(rem_eip, H2_LOCAL, H2_PEER), hub_vip_doc(), [("bgp", hub_bgp(H2_PEER))]),
        "remote": (remote_doc(hub1_eip, hub2_eip, rem_ip), remote_vip_doc(),
                   [("bgp", remote_bgp(rem_ip))]),
    }

    for name, (doc, vip_doc, singles) in targets.items():
        if args.only and name != args.only:
            continue
        if name not in devs:
            print(f"skip {name}: not in {args.devices}")
            continue
        fgt = client(devs[name])
        apply(fgt, name.upper(), [doc, vip_doc], singles, args.dry_run)
        if not args.dry_run:
            verify(fgt, name.upper())


if __name__ == "__main__":
    main()
