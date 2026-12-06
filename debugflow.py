#!/usr/bin/env python3
"""Diagnose why a VIP port-forward isn't reachable: enable debug flow on the FGT,
generate a TCP SYN from this host to <fgt_ip>:<port>, and print the flow trace."""
import socket
import sys
import threading
import time

import paramiko

KEY = "/home/ubuntu/ibnu-seoul.pem"
host = sys.argv[1]
port = int(sys.argv[2])

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(host, port=22, username="admin", key_filename=KEY,
          look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20)
chan = c.invoke_shell(width=220, height=4000)
time.sleep(3)
if chan.recv_ready():
    chan.recv(65535)

for cmd in [
    "diagnose debug disable",
    "diagnose debug flow filter clear",
    f"diagnose debug flow filter addr {host}",
    f"diagnose debug flow filter port {port}",
    "diagnose debug flow show function-name enable",
    "diagnose debug console timestamp enable",
    "diagnose debug flow trace start 40",
    "diagnose debug enable",
]:
    chan.send(cmd + "\n")
    time.sleep(0.35)
time.sleep(1)


def gen():
    for _ in range(3):
        s = socket.socket()
        s.settimeout(3)
        try:
            s.connect((host, port))
            print("connected?!")
        except Exception as e:
            print(f"connect attempt: {type(e).__name__}")
        s.close()
        time.sleep(2)


t = threading.Thread(target=gen)
t.start()
buf = ""
end = time.time() + 22
while time.time() < end:
    if chan.recv_ready():
        buf += chan.recv(65535).decode("utf-8", "replace")
        end = time.time() + 1.5
    else:
        time.sleep(0.2)
t.join()
chan.send("diagnose debug disable\n")
print(buf)
c.close()
