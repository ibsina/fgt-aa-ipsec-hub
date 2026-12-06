#!/usr/bin/env python3
"""Capture on a FortiGate interface while generating ICMP + TCP traffic from here."""
import socket
import subprocess
import sys
import threading
import time

import paramiko

KEY = "/home/ubuntu/ibnu-seoul.pem"
host = sys.argv[1]
iface = sys.argv[2] if len(sys.argv) > 2 else "port1"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(host, port=22, username="admin", key_filename=KEY,
          look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20)
chan = c.invoke_shell(width=220, height=4000)
time.sleep(3)
if chan.recv_ready():
    chan.recv(65535)
chan.send(f"diagnose sniffer packet {iface} 'icmp or tcp port 2222' 4 40 a\n")


def gen():
    time.sleep(2)
    for _ in range(4):
        subprocess.run(["ping", "-c", "1", "-W", "2", host], capture_output=True)
        s = socket.socket()
        s.settimeout(2)
        try:
            s.connect((host, 2222))
        except Exception:
            pass
        s.close()
        time.sleep(1)


t = threading.Thread(target=gen)
t.start()
buf = ""
end = time.time() + 18
while time.time() < end:
    if chan.recv_ready():
        buf += chan.recv(65535).decode("utf-8", "replace")
        end = time.time() + 1.2
    else:
        time.sleep(0.2)
t.join()
print(buf)
c.close()
