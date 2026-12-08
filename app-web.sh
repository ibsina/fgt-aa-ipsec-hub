#!/bin/bash
# Installs nginx and generates a landing page that reports this instance's
# location facts (private IP, VPC, subnet, region, AZ, instance id).
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y nginx

TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600")
md() { curl -s -H "X-aws-ec2-metadata-token: $TOKEN" "http://169.254.169.254/latest/meta-data/$1"; }
REGION=$(md placement/region)
AZ=$(md placement/availability-zone)
INST=$(md instance-id)
IP=$(md local-ipv4)
MAC=$(md mac)
VPC=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" "http://169.254.169.254/latest/meta-data/network/interfaces/macs/$MAC/vpc-id")
SUBNET=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" "http://169.254.169.254/latest/meta-data/network/interfaces/macs/$MAC/subnet-id")
HOST=$(hostname)
case "$IP" in
  192.168.50.*)  APP="App VPC1"; SUBCIDR="192.168.50.0/24" ;;
  192.168.100.*) APP="App VPC2"; SUBCIDR="192.168.100.0/24" ;;
  *)             APP="App VPC";  SUBCIDR="" ;;
esac

cat > /var/www/html/index.html <<HTML
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$APP &middot; $AZ</title>
<style>
  :root { --bg1:#0b1220; --bg2:#111c33; --card:#16223d; --line:#26324f; --txt:#e8eefc; --mut:#93a3c4; --acc:#41d1a7; --acc2:#5aa9ff; }
  * { box-sizing:border-box; }
  body { margin:0; min-height:100vh; font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
         color:var(--txt); background:radial-gradient(1200px 600px at 15% -10%,#1c2c52 0%,transparent 60%),
         radial-gradient(1000px 500px at 110% 10%,#123240 0%,transparent 55%),
         linear-gradient(160deg,var(--bg1),var(--bg2)); display:flex; align-items:center; justify-content:center; padding:28px; }
  .wrap { width:100%; max-width:900px; }
  .top { display:flex; align-items:center; justify-content:space-between; gap:16px; margin-bottom:18px; }
  .brand { display:flex; align-items:center; gap:12px; }
  .dot { width:12px; height:12px; border-radius:50%; background:var(--acc); box-shadow:0 0 16px var(--acc); }
  h1 { font-size:26px; margin:0; letter-spacing:.2px; }
  .sub { color:var(--mut); font-size:13px; margin-top:2px; }
  .badge { font-size:12px; font-weight:700; letter-spacing:.6px; text-transform:uppercase; padding:8px 14px; border-radius:999px;
           background:linear-gradient(90deg,rgba(65,209,167,.18),rgba(90,169,255,.18)); border:1px solid var(--line); color:var(--acc); }
  .card { background:linear-gradient(180deg,rgba(255,255,255,.03),rgba(255,255,255,0)) , var(--card);
          border:1px solid var(--line); border-radius:18px; padding:26px; box-shadow:0 20px 50px rgba(0,0,0,.45); }
  .grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  @media (max-width:640px){ .grid{ grid-template-columns:1fr; } h1{font-size:22px} }
  .row { background:rgba(255,255,255,.02); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  .k { font-size:11px; letter-spacing:.12em; text-transform:uppercase; color:var(--mut); margin-bottom:6px; }
  .v { font-size:16px; font-weight:600; word-break:break-all; }
  .v.mono { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:14px; }
  .wide { grid-column:1 / -1; }
  .foot { color:var(--mut); font-size:12px; text-align:center; margin-top:18px; }
  .pill { display:inline-block; padding:3px 10px; border-radius:999px; background:rgba(90,169,255,.16); border:1px solid var(--line); color:var(--acc2); font-size:12px; font-weight:600; }
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div class="brand">
      <span class="dot"></span>
      <div>
        <h1>$APP</h1>
        <div class="sub">FortiGate A/A IPsec hub lab &middot; behind the firewall (TGW &rarr; hub &rarr; IPsec)</div>
      </div>
    </div>
    <span class="badge">$AZ</span>
  </div>
  <div class="card">
    <div class="grid">
      <div class="row"><div class="k">Private IPv4</div><div class="v mono">$IP</div></div>
      <div class="row"><div class="k">Availability Zone</div><div class="v mono">$AZ</div></div>
      <div class="row"><div class="k">Region</div><div class="v mono">$REGION</div></div>
      <div class="row"><div class="k">Subnet</div><div class="v mono">$SUBNET<div class="sub">$SUBCIDR</div></div></div>
      <div class="row wide"><div class="k">VPC ID</div><div class="v mono">$VPC</div></div>
      <div class="row"><div class="k">Instance ID</div><div class="v mono">$INST</div></div>
      <div class="row"><div class="k">Hostname</div><div class="v mono">$HOST</div></div>
    </div>
  </div>
  <div class="foot">Served by nginx on <span class="pill">$HOST</span> &middot; $APP / $AZ / $REGION</div>
</div>
</body>
</html>
HTML

nginx -t && systemctl enable --now nginx && systemctl restart nginx
