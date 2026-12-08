#!/usr/bin/env python3
"""Run raw FortiOS CLI commands on a FortiGate over SSH (key auth).

Usage:
  python3 fgt_cli.py <host> "cmd1" "cmd2" ...
  python3 fgt_cli.py <host> --stdin   # reads commands (one per line) from stdin
"""
import sys
import time

import paramiko

KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"


def drain(chan, seconds):
    buf = ""
    end = time.time() + seconds
    while time.time() < end:
        if chan.recv_ready():
            buf += chan.recv(65535).decode("utf-8", "replace")
            end = time.time() + 1.2
        else:
            time.sleep(0.2)
    return buf


def main():
    host = sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[2] == "--stdin":
        cmds = [l.rstrip("\n") for l in sys.stdin if l.strip()]
    else:
        cmds = sys.argv[2:]

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, port=22, username="admin", key_filename=KEY,
              look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20)
    chan = c.invoke_shell(width=220, height=2000)
    drain(chan, 4)
    chan.send("config system console\nset output standard\nend\n")
    time.sleep(0.4)
    drain(chan, 1)
    for cmd in cmds:
        chan.send(cmd + "\n")
        out = drain(chan, 16)
        print(f"\n$ {cmd}\n{out}")
    c.close()


if __name__ == "__main__":
    main()
