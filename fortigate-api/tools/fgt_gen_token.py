#!/usr/bin/env python3
"""fgt_gen_token.py - mint a REST API token on FortiOS 8.0 (the generate-key flow).

On FortiOS 8.0 you cannot `set api-key <value>` on a system api-user (the CLI
rejects it: "value parse error before '*'"). Instead you create the api-user, then
run `execute api-user generate-key <user>`, which prompts for the *current*
administrator's password and prints the token.

This tool logs in over SSH as an admin whose password you know, creates/updates the
api-user, runs generate-key, and prints the resulting FGT_HOST / FGT_TOKEN.

Usage:
    python3 tools/fgt_gen_token.py <fgt-host> \
        --ssh-user api-admin --ssh-key /path/key.pem \
        --admin-pass '<current-admin-password>' \
        --api-user hermes-api --trust 54.180.138.29/32 [--port 8443]

Run with the paramiko-enabled interpreter:
  /home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
"""
import argparse
import re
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


def netmask(prefix):
    return {"8": "255.0.0.0", "16": "255.255.0.0", "24": "255.255.255.0",
            "32": "255.255.255.255"}.get(str(prefix), "255.255.255.0")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--ssh-user", default="admin")
    ap.add_argument("--ssh-key", default="/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem")
    ap.add_argument("--admin-pass", required=True, help="password of --ssh-user")
    ap.add_argument("--api-user", default="hermes-api")
    ap.add_argument("--trust", default="0.0.0.0/0")
    ap.add_argument("--port", type=int, default=8443, help="admin HTTPS port (for the printed export)")
    args = ap.parse_args()

    net, prefix = (args.trust.split("/") + ["32"])[:2]
    mask = netmask(prefix)
    setup = [
        "config system api-user",
        f'edit "{args.api_user}"',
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
    c.connect(args.host, port=22, username=args.ssh_user, key_filename=args.ssh_key,
              look_for_keys=False, allow_agent=False, timeout=30, banner_timeout=30)
    chan = c.invoke_shell(width=200, height=2000)
    drain(chan, 3)
    for cmd in ["config system console", "set output standard", "end"]:
        chan.send(cmd + "\n"); time.sleep(0.2)
    drain(chan, 1)

    for cmd in setup:
        chan.send(cmd + "\n"); time.sleep(0.2)
    out = drain(chan, 3)
    if "Command fail" in out or "parse error" in out:
        print(out, file=sys.stderr)
        sys.exit(f"FAILED to configure api-user on {args.host}")

    # generate-key -> password prompt -> token
    chan.send(f"execute api-user generate-key {args.api_user}\n")
    drain(chan, 2)
    chan.send(args.admin_pass + "\n")
    out = drain(chan, 6)
    c.close()

    if "Failed to generate" in out or "Incorrect" in out:
        print(out, file=sys.stderr)
        sys.exit(f"generate-key failed on {args.host}")

    # The token is a long token on its own line after the key label.
    m = re.search(r"(?:API key|apikey|key)\s*[:=]?\s*([A-Za-z0-9]{32,})", out)
    if not m:
        # fall back: the longest hex/base64-ish token-like string in the output
        cands = re.findall(r"\b[A-Za-z0-9]{32,}\b", out)
        cands = [x for x in cands if x != args.api_user]
        if not cands:
            print(out, file=sys.stderr)
            sys.exit(f"could not parse token on {args.host}")
        m = type("M", (), {"group": lambda self, i: cands[0]})()
    token = m.group(1)

    print(f"# {args.host}: api-user '{args.api_user}' ready, token minted")
    print(f"export FGT_HOST={args.host}")
    print(f"export FGT_PORT={args.port}")
    print(f"export FGT_TOKEN={token}")


if __name__ == "__main__":
    main()
