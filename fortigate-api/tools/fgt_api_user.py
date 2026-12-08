#!/usr/bin/env python3
"""Create a REST API admin (api-user) on a FortiGate over SSH and print its token.

FortiGates often have only an SSH-key admin and no API token yet. This bootstraps
one so fortiapi.py / fgt_apply.py can drive the box over HTTPS. Idempotent: if the
api-user already exists it just resets the key and trusthost.

Usage:
    python3 tools/fgt_api_user.py <fgt-host> [--key <path>] [--user hermes-api] \
        [--trust 10.0.0.0/16] [--token <value>]

Defaults: key /home/ubuntu/ibnu-seoul.pem, trust 10.0.0.0/16 (VPC-internal),
auto-generated 32-hex token. Run with the paramiko-enabled interpreter:
    /home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
"""
import argparse
import secrets
import sys
import time

import paramiko


def drain(chan, seconds):
    buf, end = "", time.time() + seconds
    while time.time() < end:
        if chan.recv_ready():
            buf += chan.recv(65535).decode("utf-8", "replace")
            end = time.time() + 1.0
        else:
            time.sleep(0.15)
    return buf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--key", default="/home/ubuntu/ibnu-seoul.pem")
    ap.add_argument("--user", default="hermes-api")
    ap.add_argument("--trust", default="10.0.0.0/16")
    ap.add_argument("--token", default=None)
    args = ap.parse_args()

    token = args.token or secrets.token_hex(16)
    net, mask = args.trust.split("/")
    mask = {"16": "255.255.0.0", "24": "255.255.255.0", "8": "255.0.0.0",
            "32": "255.255.255.255"}.get(mask, "255.255.255.0")

    cmds = [
        "config system api-user",
        f'edit "{args.user}"',
        f'set api-key "{token}"',
        'set accprofile "super_admin"',
        "config trusthost",
        "edit 1",
        f"set ipv4-trusthost {net} {mask}",
        "next",
        "end",
        "next",
        "end",
    ]

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(args.host, port=22, username="admin", key_filename=args.key,
              look_for_keys=False, allow_agent=False, timeout=30, banner_timeout=30)
    chan = c.invoke_shell(width=200, height=2000)
    drain(chan, 3)
    for cmd in ["config system console", "set output standard", "end"]:
        chan.send(cmd + "\n"); time.sleep(0.2)
    drain(chan, 1)
    for cmd in cmds:
        chan.send(cmd + "\n"); time.sleep(0.2)
    out = drain(chan, 4)
    c.close()

    # FortiOS CLI error strings (avoid matching the word "error" in banners).
    bad = any(s in out for s in ("Command fail", "Unknown action", "parse error",
                                 "Attribute '", "not allowed"))
    if bad:
        print(out, file=sys.stderr)
        sys.exit(f"FAILED to create api-user on {args.host}")
    print(f"# api-user '{args.user}' ready on {args.host} (trusthost {args.trust})")
    print(f"export FGT_HOST={args.host}")
    print(f"export FGT_TOKEN={token}")


if __name__ == "__main__":
    main()
