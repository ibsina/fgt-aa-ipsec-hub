#!/usr/bin/env python3
"""Sniff packets on a FortiGate for N seconds. Usage: sniff.py <host> <filter> <secs>"""
import sys
import time

import paramiko

KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"
host, filt, secs = sys.argv[1], sys.argv[2], int(sys.argv[3])

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(host, port=22, username="admin", key_filename=KEY,
          look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20)
chan = c.invoke_shell(width=220, height=4000)
time.sleep(3)
if chan.recv_ready():
    chan.recv(65535)
chan.send(f"diagnose sniffer packet any '{filt}' 4 {secs} a\n")
buf = ""
end = time.time() + secs + 6
while time.time() < end:
    if chan.recv_ready():
        buf += chan.recv(65535).decode("utf-8", "replace")
        end = time.time() + 1.0
    else:
        time.sleep(0.2)
print(buf)
c.close()
