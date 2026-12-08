#!/usr/bin/env python3
"""Push the site-to-site IPsec + eBGP configuration to the three FortiGates.

Runs AFTER `terraform apply` (the FortiGates' public EIPs are only known then,
so this peer-address-dependent config cannot live in cloud-init).

Topology:
  - Hub FGT1 (AS 7115) <-- IPsec tunnel 169.254.1.0/30 --> Remote FGT (AS 65010)
  - Hub FGT2 (AS 7116) <-- IPsec tunnel 169.254.1.4/30 --> Remote FGT (AS 65010)
  - Both hub FGTs also run GRE + eBGP (AS 64512) to the AWS Transit Gateway (baked
    into cloud-init), so App VPCs reach the branch via TGW -> hub -> IPsec -> branch.

Usage:  python3 provision_fgt.py
Reads terraform outputs from the current directory.
"""
import json
import subprocess
import sys
import time

import paramiko

DIR = "/home/ubuntu/projects/fgt-aa-ipsec-hub"
KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"
PSK = "Fortinet_IPsec_2026!"  # UNUSED: IPsec now uses X.509 (signature) auth, not PSK
# TCP-AO (RFC 5925) key shared by the branch<->hub BGP sessions. Must match on all
# three FortiGates; applied via a router key-chain referenced by `set auth-options`.
BGP_AO_KEY = "Fortinet_BGP_AO_2026!"
REMOTE_ASN = 65010
HUB1_ASN = 7115
HUB2_ASN = 7116

# tunnel /30s
H1_LOCAL, H1_PEER = "169.254.1.1", "169.254.1.2"   # hub1 side .1 / remote side .2
H2_LOCAL, H2_PEER = "169.254.1.5", "169.254.1.6"   # hub2 side .5 / remote side .6


def tf_outputs():
    out = subprocess.check_output(["terraform", "output", "-json"], cwd=DIR)
    return json.loads(out)


def drain(chan, seconds, idle_stop=True):
    buf = ""
    end = time.time() + seconds
    while time.time() < end:
        if chan.recv_ready():
            buf += chan.recv(65535).decode("utf-8", "replace")
            if idle_stop:
                end = time.time() + 1.2
        else:
            time.sleep(0.2)
    return buf


def connect(host):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, port=22, username="admin", key_filename=KEY,
              look_for_keys=False, allow_agent=False, timeout=30, banner_timeout=30)
    return c


def push_config(host, lines, label):
    print(f"\n========== {label} ({host}) ==========")
    c = connect(host)
    chan = c.invoke_shell(width=220, height=2000)
    drain(chan, 4)
    # disable paging / set non-interactive output
    for cmd in ["config system console", "set output standard", "end"]:
        chan.send(cmd + "\n")
        time.sleep(0.3)
    drain(chan, 2)
    for ln in lines:
        chan.send(ln + "\n")
        time.sleep(0.10)
        # FortiOS may print a confirm prompt for some ops
        if chan.recv_ready():
            chunk = chan.recv(65535).decode("utf-8", "replace")
            if "y/n" in chunk.lower():
                chan.send("y\n")
                time.sleep(0.3)
    out = drain(chan, 6)
    print(out[-3000:])
    c.close()
    return out


def run_show(host, cmds):
    c = connect(host)
    chan = c.invoke_shell(width=220, height=2000)
    drain(chan, 4)
    chan.send("config system console\nset output standard\nend\n")
    time.sleep(0.5)
    drain(chan, 1)
    out = ""
    for cmd in cmds:
        chan.send(cmd + "\n")
        out += f"\n$ {cmd}\n" + drain(chan, 8)
    c.close()
    return out


def hub_config(hub_id, remote_eip, local, peer, asn):
    return [
        "config vpn ipsec phase1-interface",
        f'edit "to-branch"',
        'set interface "port1"',
        "set type static",
        "set net-device enable",
        f"set remote-gw {remote_eip}",
        # X.509 (signature) authentication via a user peer bound to Fortinet_CA,
        # instead of a pre-shared key.
        "set authmethod signature",
        'set certificate "Fortinet_Factory"',
        'set peer "fgt-peer"',
        "set proposal aes256-sha256",
        # Post-Quantum Cryptography: ML-KEM-1024 (FIPS 203) hybrid key exchange
        # (RFC 9370 ADDKE) + childless IKEv2 (RFC 6023) so IKE_INTERMEDIATE/FE can run.
        "set addke1 ml-kem-1024",
        "set childless-ike enable",
        "set dpd on-demand",
        "set dpd-retrycount 2",
        "set dpd-retryinterval 2",
        "next",
        "end",
        "config vpn ipsec phase2-interface",
        f'edit "to-branch"',
        f'set phase1name "to-branch"',
        "set proposal aes256-sha256",
        "set addke1 ml-kem-1024",
        "next",
        "end",
        "config system interface",
        f'edit "to-branch"',
        f"set ip {local} 255.255.255.255",
        f"set remote-ip {peer} 255.255.255.255",
        "next",
        "end",
        "config router bgp",
        "set keepalive-timer 1",
        "set holdtime-timer 3",
        "config neighbor",
        f'edit "{peer}"',
        f"set remote-as {REMOTE_ASN}",
        # TCP-AO (RFC 5925) via key-chain. No `set password` => no MD5 fallback.
        'set auth-options "bgp-ao"',
        "next",
        "end",
        "end",
        "config firewall policy",
        "edit 10",
        'set name "remote-to-transit"',
        'set srcintf "to-branch"',
        'set dstintf "tgwc"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "all"',
        'set schedule "always"',
        'set service "ALL"',
        "next",
        "edit 11",
        'set name "transit-to-remote"',
        'set srcintf "tgwc"',
        'set dstintf "to-branch"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "all"',
        'set schedule "always"',
        'set service "ALL"',
        "next",
        "end",
    ]


def remote_config(hub1_eip, hub2_eip, remote_ip):
    lines = [
        "config vpn ipsec phase1-interface",
        'edit "to-hub1"',
        'set interface "port1"',
        "set type static",
        "set net-device enable",
        f"set remote-gw {hub1_eip}",
        # X.509 (signature) authentication via a user peer bound to Fortinet_CA,
        # instead of a pre-shared key.
        "set authmethod signature",
        'set certificate "Fortinet_Factory"',
        'set peer "fgt-peer"',
        "set proposal aes256-sha256",
        "set addke1 ml-kem-1024",
        "set childless-ike enable",
        "set dpd on-demand",
        "set dpd-retrycount 2",
        "set dpd-retryinterval 2",
        "next",
        'edit "to-hub2"',
        'set interface "port1"',
        "set type static",
        "set net-device enable",
        f"set remote-gw {hub2_eip}",
        # X.509 (signature) authentication via a user peer bound to Fortinet_CA,
        # instead of a pre-shared key.
        "set authmethod signature",
        'set certificate "Fortinet_Factory"',
        'set peer "fgt-peer"',
        "set proposal aes256-sha256",
        "set addke1 ml-kem-1024",
        "set childless-ike enable",
        "set dpd on-demand",
        "set dpd-retrycount 2",
        "set dpd-retryinterval 2",
        "next",
        "end",
        "config vpn ipsec phase2-interface",
        'edit "to-hub1"',
        'set phase1name "to-hub1"',
        "set proposal aes256-sha256",
        "set addke1 ml-kem-1024",
        "next",
        'edit "to-hub2"',
        'set phase1name "to-hub2"',
        "set proposal aes256-sha256",
        "set addke1 ml-kem-1024",
        "next",
        "end",
        "config system interface",
        'edit "to-hub1"',
        f"set ip {H1_PEER} 255.255.255.255",
        f"set remote-ip {H1_LOCAL} 255.255.255.255",
        "next",
        'edit "to-hub2"',
        f"set ip {H2_PEER} 255.255.255.255",
        f"set remote-ip {H2_LOCAL} 255.255.255.255",
        "next",
        "end",
        "config router bgp",
        f"set as {REMOTE_ASN}",
        f"set router-id {remote_ip}",
        # Aggressive timers so a branch<->hub BGP session drops in <=9s when a hub dies
        "set keepalive-timer 1",
        "set holdtime-timer 3",
        "config neighbor",
        f'edit "{H1_LOCAL}"',
        f"set remote-as {HUB1_ASN}",
        'set auth-options "bgp-ao"',
        "next",
        f'edit "{H2_LOCAL}"',
        f"set remote-as {HUB2_ASN}",
        'set auth-options "bgp-ao"',
        "next",
        "end",
        "config redistribute connected",
        "set status enable",
        "end",
        "end",
        "config firewall policy",
        "edit 10",
        'set name "hub1-to-lan"',
        'set srcintf "to-hub1"',
        'set dstintf "port2"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "all"',
        'set schedule "always"',
        'set service "ALL"',
        "next",
        "edit 11",
        'set name "lan-to-hub1"',
        'set srcintf "port2"',
        'set dstintf "to-hub1"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "all"',
        'set schedule "always"',
        'set service "ALL"',
        "next",
        "edit 12",
        'set name "hub2-to-lan"',
        'set srcintf "to-hub2"',
        'set dstintf "port2"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "all"',
        'set schedule "always"',
        'set service "ALL"',
        "next",
        "edit 13",
        'set name "lan-to-hub2"',
        'set srcintf "port2"',
        'set dstintf "to-hub2"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "all"',
        'set schedule "always"',
        'set service "ALL"',
        "next",
        "end",
    ]
    return lines


def hub_vip_config(own_eip):
    """Port-forward VIPs so the behind-FGT App Ubuntus can be reached from outside.

    NB: on AWS the Elastic IP is 1:1 NAT'd to the instance's private IP, so the
    FortiGate only ever sees the private destination address. The VIP must therefore
    use extip 0.0.0.0 (= match the interface IP), NOT the public EIP.
    """
    return [
        "config firewall vip",
        "edit \"app1-ubuntu-ssh\"",
        "set extip 0.0.0.0",
        "set extintf \"port1\"",
        "set portforward enable",
        "set mappedip \"192.168.50.200\"",
        "set extport 2222",
        "set mappedport 22",
        "next",
        "edit \"app2-ubuntu-ssh\"",
        "set extip 0.0.0.0",
        "set extintf \"port1\"",
        "set portforward enable",
        "set mappedip \"192.168.100.200\"",
        "set extport 2223",
        "set mappedport 22",
        "next",
        "end",
        "config firewall policy",
        "edit 20",
        "set name \"vip-app1-ssh\"",
        "set srcintf \"port1\"",
        "set dstintf \"tgwc\"",
        "set action accept",
        "set srcaddr \"all\"",
        "set dstaddr \"app1-ubuntu-ssh\"",
        "set schedule \"always\"",
        "set service \"ALL\"",
        "set nat enable",
        "next",
        "edit 21",
        "set name \"vip-app2-ssh\"",
        "set srcintf \"port1\"",
        "set dstintf \"tgwc\"",
        "set action accept",
        "set srcaddr \"all\"",
        "set dstaddr \"app2-ubuntu-ssh\"",
        "set schedule \"always\"",
        "set service \"ALL\"",
        "set nat enable",
        "next",
        "end",
    ]


def remote_vip_config(own_eip):
    """Port-forward VIP so the behind-FGT branch Ubuntu can be reached from outside.
    extip 0.0.0.0 = match the interface IP (AWS 1:1 EIP NAT hides the public IP)."""
    return [
        "config firewall vip",
        "edit \"remote-ubuntu-ssh\"",
        "set extip 0.0.0.0",
        "set extintf \"port1\"",
        "set portforward enable",
        "set mappedip \"172.16.0.100\"",
        "set extport 2222",
        "set mappedport 22",
        "next",
        "end",
        "config firewall policy",
        "edit 20",
        "set name \"vip-remote-ubuntu-ssh\"",
        "set srcintf \"port1\"",
        "set dstintf \"port2\"",
        "set action accept",
        "set srcaddr \"all\"",
        "set dstaddr \"remote-ubuntu-ssh\"",
        "set schedule \"always\"",
        "set service \"ALL\"",
        "set nat enable",
        "next",
        "end",
    ]


def hub_http_vip_config():
    """HTTP VIPs: expose each App VPC Ubuntu's nginx (port 80) through the hub.

    extport 8081 -> 192.168.50.200:80 (App VPC1), 8082 -> 192.168.100.200:80 (App VPC2).
    extip 0.0.0.0 = match the interface IP (AWS 1:1 EIP NAT hides the public IP)."""
    return [
        "config firewall vip",
        'edit "app1-ubuntu-http"',
        "set extip 0.0.0.0",
        'set extintf "port1"',
        "set portforward enable",
        'set mappedip "192.168.50.200"',
        "set extport 8081",
        "set mappedport 80",
        "next",
        'edit "app2-ubuntu-http"',
        "set extip 0.0.0.0",
        'set extintf "port1"',
        "set portforward enable",
        'set mappedip "192.168.100.200"',
        "set extport 8082",
        "set mappedport 80",
        "next",
        "end",
        "config firewall policy",
        "edit 22",
        'set name "vip-app1-http"',
        'set srcintf "port1"',
        'set dstintf "tgwc"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "app1-ubuntu-http"',
        'set schedule "always"',
        'set service "ALL"',
        "set nat enable",
        "next",
        "edit 23",
        'set name "vip-app2-http"',
        'set srcintf "port1"',
        'set dstintf "tgwc"',
        "set action accept",
        'set srcaddr "all"',
        'set dstaddr "app2-ubuntu-http"',
        'set schedule "always"',
        'set service "ALL"',
        "set nat enable",
        "next",
        "end",
    ]


def bgp_ao_keychain():
    """TCP-AO key-chain for the branch<->hub BGP sessions (RFC 5925).

    A neighbor references it with `set auth-options`. FortiOS only exposes
    auth-options when NO MD5 `password` is set on the neighbor, so there is no
    MD5 fallback: if the peer cannot do TCP-AO the session simply fails."""
    return [
        "config router key-chain",
        'edit "bgp-ao"',
        "config key",
        "edit 1",
        f'set key-string "{BGP_AO_KEY}"',
        "set algorithm cmac-aes128",
        "set accept-lifetime 00:00:00 01 01 2020 2147483646",
        "set send-lifetime 00:00:00 01 01 2020 2147483646",
        "next",
        "end",
        "next",
        "end",
    ]


def ipsec_peer_object():
    """User peer referenced by the IPsec phase1 `set peer` for X.509 (signature) auth.

    Bound to the built-in Fortinet_CA, so each FortiGate validates the peer's
    Fortinet_Factory certificate against it. No pre-shared key is used."""
    return [
        "config user peer",
        'edit "fgt-peer"',
        'set ca "Fortinet_CA"',
        "next",
        "end",
    ]


def main():
    o = tf_outputs()
    hub1 = o["FGTPublicIP"]["value"]
    hub2 = o["FGTPublicIP2"]["value"]
    rem = o["RemoteFGTIP"]["value"]
    print(f"hub1={hub1}  hub2={hub2}  remote={rem}")

    push_config(hub1, bgp_ao_keychain(), "HUB FGT1 (TCP-AO key-chain)")
    push_config(hub2, bgp_ao_keychain(), "HUB FGT2 (TCP-AO key-chain)")
    push_config(rem, bgp_ao_keychain(), "REMOTE FGT (TCP-AO key-chain)")

    # IPsec X.509 (signature) peer object must exist before the phase1 `set peer`
    for h, lab in ((hub1, "HUB FGT1"), (hub2, "HUB FGT2"), (rem, "REMOTE FGT")):
        push_config(h, ipsec_peer_object(), f"{lab} (IPsec X.509 peer object)")

    push_config(hub1, hub_config(1, rem, H1_LOCAL, H1_PEER, HUB1_ASN), "HUB FGT1")
    push_config(hub1, hub_vip_config(hub1), "HUB FGT1 (VIPs)")
    push_config(hub1, hub_http_vip_config(), "HUB FGT1 (HTTP VIPs)")
    push_config(hub2, hub_config(2, rem, H2_LOCAL, H2_PEER, HUB2_ASN), "HUB FGT2")
    push_config(hub2, hub_http_vip_config(), "HUB FGT2 (HTTP VIPs)")
    push_config(rem, remote_config(hub1, hub2, o["RemoteUbuntuPrivateIP"]["value"]), "REMOTE FGT")
    push_config(rem, remote_vip_config(rem), "REMOTE FGT (VIP)")

    print("\n\n########## VERIFY ##########")
    for host, label in [(hub1, "HUB FGT1"), (hub2, "HUB FGT2"), (rem, "REMOTE FGT")]:
        print(f"\n===== {label} ({host}) =====")
        cmds = [
            "get vpn ipsec tunnel summary",
            "get router info bgp summary",
            "show vpn ipsec phase1-interface",
            "diagnose vpn ike gateway list",
        ]
        if label != "REMOTE FGT":
            # FGSP session-sync verification on the two A/A hubs
            cmds += ["get system ha status", "show system standalone-cluster",
                     "diagnose sys session sync"]
        print(run_show(host, cmds))


if __name__ == "__main__":
    sys.exit(main())
