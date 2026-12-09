#!/usr/bin/env python3
"""Continuous ping FROM a FortiGate, drained for the FULL run.

fgt_cli.py's drain() returns 1.2s after the last byte, so it truncates a long
ping (the first reply can be >1.2s after the header). This drains a fixed window
instead, so packet loss across an event (e.g. a cert roll) can be measured.

Usage: fgt_ping.py <fgt-host> <target-ip> [count]   # default 90 (~90s)
"""
import sys
import time

import paramiko

KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"


def main():
    host, target = sys.argv[1], sys.argv[2]
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 90

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, port=22, username="admin", key_filename=KEY,
              look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20)
    ch = c.invoke_shell(width=200, height=4000)

    def drain(secs):
        buf, end = "", time.time() + secs
        while time.time() < end:
            if ch.recv_ready():
                buf += ch.recv(65535).decode("utf-8", "replace")
            else:
                time.sleep(0.2)
        return buf

    drain(4)
    ch.send("config system console\nset output standard\nend\n")
    time.sleep(0.4)
    drain(1)
    ch.send(f"execute ping-options repeat-count {count}\n")
    time.sleep(0.5)
    drain(1)
    ch.send(f"execute ping {target}\n")
    print(drain(count + 20), flush=True)
    c.close()


if __name__ == "__main__":
    main()
