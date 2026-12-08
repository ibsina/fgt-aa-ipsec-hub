#!/usr/bin/env python3
"""Hypothesis: the phase1 `certificate` datasource only offers proper LEAF
certs (CA:FALSE + keyUsage/extendedKeyUsage). `openssl req -x509` on OpenSSL
3.x emits CA:TRUE with no keyUsage, which FortiOS treats as a CA cert.

Generate a leaf cert the correct way and see whether it becomes selectable."""
import base64
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.request

import paramiko

FGT = "43.217.194.200"
TOKEN = sys.argv[1]
KEY = "/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem"
WORK = "/home/ubuntu/.hermes/cache/scratch/certleaf"
os.makedirs(WORK, exist_ok=True)
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def api(method, path, body=None):
    req = urllib.request.Request(
        f"https://{FGT}:8443/api/v2{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
        method=method)
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=40) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode())


tag = "leaf-2026"
key, crt = f"{WORK}/{tag}.key", f"{WORK}/{tag}.crt"
ext = f"{WORK}/leaf.ext"
with open(ext, "w") as fh:
    fh.write("basicConstraints=critical,CA:FALSE\n"
             "keyUsage=critical,digitalSignature,keyEncipherment\n"
             "extendedKeyUsage=serverAuth,clientAuth\n"
             "subjectAltName=DNS:leaf-2026\n")
subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, capture_output=True)
subprocess.run(["openssl", "req", "-new", "-key", key, "-out", f"{WORK}/{tag}.csr",
                "-subj", f"/C=MY/O=Demo/CN={tag}"], check=True, capture_output=True)
subprocess.run(["openssl", "x509", "-req", "-in", f"{WORK}/{tag}.csr", "-signkey", key,
                "-out", crt, "-days", "365", "-sha256", "-extfile", ext],
               check=True, capture_output=True)
print(subprocess.run(["openssl", "x509", "-in", crt, "-noout", "-text"], capture_output=True,
                     text=True).stdout.split("X509v3 extensions:")[1][:400])

b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
r = api("POST", "/monitor/vpn-certificate/local/import?vdom=root",
        {"type": "regular", "certname": tag, "scope": "vdom",
         "file_content": b64(crt), "key_file_content": b64(key), "password": ""})
print("import:", r.get("status"), r.get("error"))

cli = paramiko.SSHClient()
cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
cli.connect(FGT, port=22, username="admin", key_filename=KEY,
            look_for_keys=False, allow_agent=False, timeout=30, banner_timeout=30)
chan = cli.invoke_shell(width=220, height=3000)
time.sleep(4)
chan.recv(65535)
for cmd in ("config vpn ipsec phase1-interface", "edit to-branch",
            "set certificate ?", "abort"):
    chan.send(cmd + "\n")
    time.sleep(2.5)
buf, end = "", time.time() + 8
while time.time() < end:
    if chan.recv_ready():
        buf += chan.recv(65535).decode("utf-8", "replace")
        end = time.time() + 1.0
    else:
        time.sleep(0.2)
cli.close()
out = buf.replace("\r", "")
print("leaf-2026 listed in phase1 datasource:", "leaf-2026" in out)
for line in out.splitlines():
    if "leaf" in line:
        print("  ", line.strip())
