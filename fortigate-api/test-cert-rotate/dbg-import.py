#!/usr/bin/env python3
"""Debug the -396 on /monitor/vpn-certificate/local/import.

Enables `diagnose debug application httpsd -1` on the FGT over SSH, fires the
import request from inside the same session, drains the debug output and prints it.
"""
import base64
import ssl
import sys
import time
import urllib.request

import paramiko

KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"
HOST = sys.argv[1] if len(sys.argv) > 1 else "43.217.194.200"
TOKEN = sys.argv[2]
CERT = "/home/ubuntu/projects/fgt-aa-ipsec-hub/fortigate-api/test-cert-rotate/vpn.crt"
KEYF = "/home/ubuntu/projects/fgt-aa-ipsec-hub/fortigate-api/test-cert-rotate/vpn.key"


def drain(chan, seconds):
    buf, end = "", time.time() + seconds
    while time.time() < end:
        if chan.recv_ready():
            buf += chan.recv(65535).decode("utf-8", "replace")
            end = time.time() + 1.0
        else:
            time.sleep(0.2)
    return buf


def post(payload):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        f"https://{HOST}:8443/api/v2/monitor/vpn-certificate/local/import?vdom=root",
        data=payload.encode(),
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=30) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}: {e.read().decode()}"


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, port=22, username="admin", key_filename=KEY,
          look_for_keys=False, allow_agent=False, timeout=30, banner_timeout=30)
chan = c.invoke_shell(width=250, height=4000)
drain(chan, 4)
chan.send("diagnose debug reset\n")
time.sleep(0.5)
drain(chan, 1)
chan.send("diagnose debug console timestamp enable\n")
chan.send("diagnose debug application httpsd -1\n")
chan.send("diagnose debug enable\n")
time.sleep(1.5)
drain(chan, 1)

cert_b64 = base64.b64encode(open(CERT, "rb").read()).decode()
key_b64 = base64.b64encode(open(KEYF, "rb").read()).decode()
payload = ('{"type":"local","certname":"dbg-local","file_content":"%s",'
           '"key_file_content":"%s","password":""}' % (cert_b64, key_b64))
print("HTTP RESPONSE:", post(payload))

out = drain(chan, 12)
chan.send("diagnose debug disable\n")
chan.send("diagnose debug reset\n")
time.sleep(1)
out += drain(chan, 2)
c.close()
print("=========== HTTPSD DEBUG ===========")
print(out.replace("\r", ""))
