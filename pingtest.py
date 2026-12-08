#!/usr/bin/env python3
"""Run execute-ping on a FortiGate and print all output. Usage: pingtest.py <host> <src> <dst> [count]"""
import sys
import time

import paramiko

KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"
host, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]
count = sys.argv[4] if len(sys.argv) > 4 else "5"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(host, port=22, username="admin", key_filename=KEY,
          look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20)
chan = c.invoke_shell(width=220, height=2000)
time.sleep(3)
if chan.recv_ready():
    chan.recv(65535)
chan.send("config system console\nset output standard\nend\n")
time.sleep(0.5)
chan.recv(65535)
for cmd in (f"execute ping-options source {src}", f"execute ping {dst}"):
    chan.send(cmd + "\n")
    time.sleep(0.3)
buf = ""
end = time.time() + 30
while time.time() < end:
    if chan.recv_ready():
        buf += chan.recv(65535).decode("utf-8", "replace")
        end = time.time() + 1.5
    else:
        time.sleep(0.25)
print(buf)
c.close()
