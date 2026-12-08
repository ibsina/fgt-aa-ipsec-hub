# FortiGate Active/Active IPsec Hub on AWS

A two-FortiGate Active/Active hub in an AWS "security VPC" that terminates two
site-to-site IPsec tunnels from a remote-branch FortiGate (the simulated
"Singtel" site). Both hubs also run GRE + eBGP to an AWS Transit Gateway, so
workloads in the App VPCs reach the branch network through
`App VPC -> TGW -> hub FGT -> IPsec -> remote FGT -> branch LAN`.

Everything is created by Terraform except the tunnel + BGP configuration on the
three FortiGates, which is pushed afterwards by `provision_fgt.py` (that config
depends on the FortiGates' public EIPs, which are only known after `apply`).

---

## Topology

```
                 App VPC1 192.168.50.0/24          App VPC2 192.168.100.0/24
                 (Ubuntu 192.168.50.200)            (Ubuntu 192.168.100.200)
                          \                                /
                           \        Transit Gateway (ASN 64512, 3 VPCs)
                            \              /          \
                             GRE + eBGP   /            \  GRE + eBGP
                          +-------------+              +-------------+
                          | Hub FGT #1  |              | Hub FGT #2  |
                          | AS 7115     |              | AS 7116     |
                          +------+------+              +------+------+
                                 |  IPsec (169.254.1.0/30)  |  IPsec (169.254.1.4/30)
                                 +-----------+  +----------+
                                             |  |
                                       +-----+--+-----+
                                       | Remote FGT   |
                                       | AS 65010     |
                                       +------+-------+
                                        port2 |
                                    Remote VPC 172.16.0.0/24
                                    (Ubuntu 172.16.0.100 behind FGT; own EIP)
```

Key addresses / identifiers:

| Item                     | Value                                              |
|--------------------------|----------------------------------------------------|
| Region / AZs             | ap-southeast-5 (Malaysia) / ap-southeast-5a, -5c   |
| Hub security VPC         | 10.0.0.0/24                                        |
| Hub FGT #1 (port1/2/3)   | 10.0.0.5 / 10.0.0.21 / 10.0.0.54 (AS 7115)         |
| Hub FGT #2 (port1/2/3)   | 10.0.0.70 / 10.0.0.86 / 10.0.0.118 (AS 7116)       |
| App VPC1 / Ubuntu        | 192.168.50.0/24 / 192.168.50.200                   |
| App VPC2 / Ubuntu        | 192.168.100.0/24 / 192.168.100.200                 |
| Remote branch VPC        | 172.16.0.0/24                                      |
| Remote FGT (port1/2)     | 172.16.0.5 / 172.16.0.68 (AS 65010)                |
| Remote Ubuntu            | 172.16.0.100 (behind the FGT; own EIP, direct SSH) |
| TGW ASN                  | 64512                                              |
| TGW Connect inside CIDRs | hub1 169.254.120.0/29, hub2 169.254.102.0/29        |
| IPsec tunnel /30s        | hub1 169.254.1.0/30, hub2 169.254.1.4/30            |
| IPsec PSK                | `Fortinet_IPsec_2026!`                             |
| FortiGate admin          | user `admin`, SSH key auth (EC2 key pair)          |
| Admin GUI port           | 8443 (HTTPS)                                        |

App VPC2 (192.168.100.0/24) - its subnet, Ubuntu VM and TGW VPC attachment - sits in `az2`
(ap-southeast-5c), the same AZ as the FGT2 hub; App VPC1 stays in `az1` (FGT1's AZ).

FortiGate AMI: FGTVM-8.0.2, PAYG, x86_64, `t3.small` (2 vCPU / 2 GB — enough for
this lab, though Fortinet recommends >=4 GB; it is a supported type for 8.0 and 3 vCPU
NICs cover the hubs' port1/2/3). Test VMs are `t3.micro` Ubuntu 22.04. The EC2 key pair
is `isina-key-my` (private key `isina-key-my.pem` in this project dir).

The hub bootstrap (`fgtvm.conf` / `fgtvm2.conf`) enables asymmetric routing
(`config system settings` / `set asymroute enable`). This is required: in the A/A
setup a flow from the branch can arrive on one hub while its return comes back via
the TGW VPC attachment, and without asymroute FortiOS drops it as reverse-path
mismatch.

### FGSP session sync between the two A/A hubs

The two hubs also run **FGSP** (FortiGate Session Life Support Protocol) so a
session created on one hub is synchronised to the other - the point of an
Active/Active pair (a flow can arrive on one hub and return through the other).
Baked into `fgtvm.conf` / `fgtvm2.conf`:

```
config system standalone-cluster
    set standalone-group-id 1
    set group-member-id <0|1>          # hub1=0, hub2=1 (must differ)
    config cluster-peer
        edit 1
            set peerip <peer port3>    # hub1 peer 10.0.0.118 / hub2 peer 10.0.0.54
            set peervd "root"
            set syncvd "root"
            set interface "port3"
            set source-ip <own port3>  # hub1 10.0.0.54 / hub2 10.0.0.118
        next
    end
end
config system ha
    set session-pickup enable
    set session-pickup-nat enable
    set session-pickup-connectionless enable
    set session-pickup-expectation enable
end
```

The two hubs' port3 interfaces sit in **different** /28 subnets (hub1
10.0.0.48/28, hub2 10.0.0.112/28), so each bootstrap also adds a route to the
peer's port3 subnet via its own port3-subnet VPC router (`edit 5`: hub1
`10.0.0.112/28 via 10.0.0.49`, hub2 `10.0.0.48/28 via 10.0.0.113`). Without it
the FGSP heartbeat/session-sync traffic has no path (the route would fall to the
default route on port1) and the sync counters stay at 0.

**Config sync is deliberately NOT enabled** (`standalone-config-sync`). The two
hubs intentionally carry *different* configs (BGP ASN 7115 vs 7116, their own
GRE/TGW endpoints and tunnel IPs); config sync would let one unit overwrite the
other and break the A/A design. Only sessions are synced.

Verify FGSP:

```bash
$PY fgt_cli.py <hub-ip> "get system ha status"          # Mode: Standalone, ses_pickup: enable
$PY fgt_cli.py <hub-ip> "show system standalone-cluster" # group-id 1 + cluster-peer
$PY fgt_cli.py <hub-ip> "diagnose sys session sync"      # create/update>0, udp send/recv>0
$PY fgt_cli.py <hub-ip> "diagnose sys session list" | grep -c syn_ses  # synced on the peer
```

### Fast BGP / IPsec failover tuning (one hub down)

When a hub dies, the branch must drop that hub's tunnel + BGP session fast, or it
black-holes traffic until the default BGP hold time (180s) expires. The branch keeps the
dead hub as `best` until then. Three settings fix it, applied to all three FGTs (hub
phase1/BGP via `fgtvm*.conf`; the tunnels + branch BGP via `provision_fgt.py`):

```
config vpn ipsec phase1-interface
    edit "<to-branch|to-hub1|to-hub2>"
        set dpd on-demand         # was on-idle: DPD only when idle -> a busy dead peer is missed
        set dpd-retrycount 2
        set dpd-retryinterval 2   # peer declared dead in ~4s (2 x 2s)
    next
end
config router bgp
    set keepalive-timer 1
    set holdtime-timer 3          # backstop: BGP drops a dead session in <=3s (BGP minimum)
end
```

Measured (Malaysia, branch polled every ~3s, hub1 stopped out-of-band):

| Event                                   | Time     |
|-----------------------------------------|----------|
| hub1 stops answering                    | ~07:18:52|
| BGP session to hub1 -> Idle             | 07:18:56 |
| `to-hub1` tunnel -> down (DPD)          | 07:18:57 |
| branch route to App VPCs via hub2; branch->App 0% loss | 07:18:57 |

= **~4-5s** to detect and fail over to the surviving hub. The key change is DPD
`on-demand`: with `on-idle` a tunnel carrying traffic never probes, so a hard hub death goes
undetected until the (now 3s) BGP hold expires. DPD fires first (~3-5s); the BGP hold is the
fallback. For sub-second detection, enable BFD for BGP (`config router bgp` / `config
neighbor` / `edit <n>` / `set bfd enable`) — not enabled here.

**End-to-end (round-trip) outage is longer than the branch-side switch**, because the return
packet (App VPC -> TGW -> hub -> branch) depends on AWS TGW re-routing. Measured with a
continuous ping from the branch FGT to an App VM while the *active* hub was stopped:

| phase | time |
|---|---|
| active hub stops answering -> branch BGP Idle + route switch to the other hub | ~3-5s |
| AWS TGW marks the dead hub's Connect peer BGP `down` | ~5s (hold 3) / ~9s (hold 9) |
| round-trip ping resumes | ~14s total (hold 3) / ~19-21s (hold 9) |

**The hub <-> AWS TGW BGP timer IS tunable, and was optimized.** TGW Connect defaults to
keepalive 10 / hold 30, but AWS negotiates the **lower** proposed hold, so the FortiGate's
value wins. Setting the FGT global to keepalive 1 / hold 3 makes the effective hub<->TGW
hold 3s (verify: `get router info bgp neighbor <tgw-ip>` -> `hold time is 3`). Changing BGP
timers only takes effect when the session RESETS - force it with `execute router clear bgp ip
<neighbor>`, otherwise the old value stays. Trade-off: AWS recommends matching TGW's 10/30
for stability; 3s is aggressive - raise toward 6-9 if the overlay sessions flap. The
remaining ~10s after TGW marks the peer down is AWS-internal TGW route convergence, NOT
BGP-timer-bound and not configurable from our side; TGW Connect has no BFD.

### Post-Quantum Cryptography (PQC) for the IPsec tunnels

The branch<->hub IPsec tunnels use **hybrid post-quantum key exchange** (FortiOS 8.0 PQC,
RFC 9370 ADDKE + RFC 9242 IKE_INTERMEDIATE): the ML-KEM (FIPS 203) KEM runs in addition to the
classic DH group. Set on BOTH ends of every branch<->hub tunnel by `provision_fgt.py`:

```
config vpn ipsec phase1-interface
    edit "<to-branch|to-hub1|to-hub2>"
        set proposal aes256-sha256
        set addke1 ml-kem-1024     # FIPS 203 ML-KEM (Kyber); numeric id 1080
        set childless-ike enable   # RFC 6023, for the extra KE rounds
    next
end
config vpn ipsec phase2-interface
    edit "<to-branch|to-hub1|to-hub2>"
        set proposal aes256-sha256
        set addke1 ml-kem-1024
    next
end
```

Both peers must offer ML-KEM (they must match). Verify at runtime on the branch or a hub:
`diagnose vpn ike gateway list` -> `PQC-KEM (IKE): yes` / `PQC-KEM (all IPsec): yes`, and
`show vpn ipsec phase1-interface` -> `set addke1 ml-kem-1024`. Other KEMs exist
(`ml-kem-512/768`, plus NON-FIPS-203 `kyber*`, `frodo-*`, `bike-*`, `hqc*`); only ML-KEM
512/768/1024 are NIST FIPS 203. Use addke2..addke7 for extra KEM rounds.

**QKD is NOT configured.** The "hybrid QKD" half of the Fortinet doc needs an external
Quantum Key Distribution system that pushes keys to the FortiGate over a socket (`config vpn
qkd` with server/port/id/peer, then `set qkd allow|require` + `set qkd-hybrid` on the phase1).
This lab has no QKD appliance, so only the PQC half is enabled.

### Web servers on the App VPC Ubuntus

Each App VPC Ubuntu runs nginx serving a page that reports its own location facts (private IP,
VPC ID, subnet, region, AZ, instance id), generated at first boot by `app-web.sh` (wired into
each instance's `user_data`). Reached through hub HTTP VIP port-forwards (`extip 0.0.0.0`,
`extintf port1`; policy `srcintf port1 -> dstintf tgwc`, extport 8081/8082):

| URL | Target |
|---|---|
| `http://<HubFGT1-EIP>:8081` | App VPC1 Ubuntu 192.168.50.200:80 (az1) |
| `http://<HubFGT1-EIP>:8082` | App VPC2 Ubuntu 192.168.100.200:80 (az2) |

Caveats learned here:
- The hub port1 SG must allow 8081-8082 and each App Ubuntu SG must allow 80 (both added in TF).
- The VIP forwards reliably **only through the hub TGW picks for the return path**: the App
  Ubuntus' return traffic goes `<app> -> TGW -> one hub` (0.0.0.0/0 is propagated from BOTH
  connect peers), so Hub1's VIPs work and Hub2's do not. For a failover-proof URL, expose the
  same page via the branch FGT instead (its IPsec return path is deterministic).
- The App Ubuntus have no public IP; on FIRST boot their `user_data` `apt-get` can fail because
  the TGW Connect peers (created last, ~10 min into apply) are not up yet, so nginx does not
  install. If the page doesn't load, re-run user_data:
  `terraform apply -replace=aws_instance.app1ubuntu -replace=aws_instance.app2ubuntu`.

### TCP-AO (RFC 5925) for the branch<->hub BGP sessions

The branch<->hub eBGP sessions use **TCP Authentication Option**, not MD5, and with **no MD5
fallback**. `provision_fgt.py`:
- creates a `router key-chain "bgp-ao"` (key-string, `set algorithm cmac-aes128`, accept/send
  lifetimes) on all three FGTs, pushed before the BGP config;
- sets `set auth-options "bgp-ao"` on each branch<->hub neighbor.

FortiOS only exposes `auth-options` on a neighbor when NO MD5 `set password` is present, so
there is no MD5 fallback - a peer that cannot do TCP-AO fails the session rather than
downgrading. That is why the branch<->hub neighbors must NOT carry `set password`. The
hub<->TGW sessions are left unauthenticated (TGW Connect does not support TCP-AO).

Only **hmac-sha1** and **cmac-aes128** are supported for BGP TCP-AO; cmac-aes128 is used.
The key-chain key also requires `accept-lifetime`/`send-lifetime` or FortiOS discards it.

Verify:
```bash
diagnose sys tcp-auth-options        # per session: alg=2(aes128) addr=<peer>, keylen>
show full-configuration router bgp | grep -E 'auth-options|password'  # auth set, no password
```

Enabling `auth-options` resets the affected BGP sessions once (both ends must match).

### IPsec X.509 (signature) authentication

The branch<->hub tunnels authenticate with **X.509 certificates (IKEv2 signature auth)**, NOT a
pre-shared key. `provision_fgt.py` creates a `config user peer "fgt-peer"` bound to the built-in
**Fortinet_CA**, then each phase1 uses:

```
set authmethod signature
set certificate "Fortinet_Factory"   # this unit's local device certificate
set peer "fgt-peer"                  # validate the peer against Fortinet_CA
```

and no `psksecret`. Every FortiGate ships the `Fortinet_Factory` device certificate and the
`Fortinet_CA` CA, so no certificate import is required - Fortinet documents exactly this path.

Verify: `diagnose vpn ike gateway list` shows `peer-id-auth: yes` and a `peer-id:` carrying the
peer's certificate subject (e.g. `CN=FGTAWSYJVNISOAFD, O=Fortinet, ...`).

A private CA (own root + per-FGT leaf certs) is possible, but the FortiOS CLI cannot set a local
certificate from a PEM (only `private-key` is CLI-settable). `gen-certs.sh` at the repo root
generates a lab CA + leaf certs (`certs/`, gitignored); import those with
`execute vpn certificate local import scp|tftp` if you'd rather not use the built-in PKI.

---

## Prerequisites

* Terraform >= 1.0 (tested on 1.17.2) and the AWS provider (installed by `init`).
* AWS credentials for the deploying account. On the Hermes host these come from
  the EC2 instance role `terraform-role-ec2` (leave `access_key`/`secret_key`
  empty in `terraform.tfvars`; the AWS provider uses the default credential
  chain). That role can manage EC2/IAM/TGW but has **no** pricing or Cost
  Explorer access.
* The SSH private key for `isina-key-my` at
  `/home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem` (referenced by the
  helper scripts). The key pair must exist in the target region.
* `ssh_allowed_cidrs` in `terraform.tfvars` - the source CIDR(s) allowed to SSH
  into the remote-branch Ubuntu. It has no default, so it must be set.
* Python with **paramiko** for the helper scripts. The system `python3` does
  NOT have it; use the Hermes tools interpreter instead:

  ```
  PY=/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
  ```

---

## START (build / bring the lab back up)

```bash
cd /home/ubuntu/projects/fgt-aa-ipsec-hub

# 1. Providers (only needed once, or after changing versions.tf)
terraform init

# 2. Review, then build all AWS resources (~10-15 min)
terraform plan
terraform apply -auto-approve

# 3. Push the IPsec + eBGP config to the three FortiGates.
#    Must run AFTER apply because it uses the EIPs from the outputs.
/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3 provision_fgt.py
```

`provision_fgt.py` reads `terraform output -json`, configures hub1, hub2 and the
remote FGT, then prints the tunnel and BGP summary of each device for a first
sanity check. **Every `apply` allocates new public EIPs**, so the provision step
must be re-run after every fresh apply.

---

## VERIFY / STATUS CHECKS

Public endpoints (from `terraform output`):

| Output               | Meaning                                              |
|----------------------|------------------------------------------------------|
| `FGTPublicIP`        | Hub FGT #1 public IP (SSH / IPsec / management, 8443)|
| `FGTPublicIP2`       | Hub FGT #2 public IP                                 |
| `RemoteFGTIP`        | Remote branch FGT public IP                          |
| `AppVPC*Ubuntu*IP`   | App VPC Ubuntu public/private IP                     |
| `RemoteUbuntuPrivateIP` | Branch Ubuntu private IP                             |
| `RemoteUbuntuPublicIP`  | Branch Ubuntu EIP - direct SSH, restricted to ssh_allowed_cidrs |

Tunnel + BGP status from the FortiGates:

```bash
PY=/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
cd /home/ubuntu/projects/fgt-aa-ipsec-hub

# Per device (replace IP with the current output values)
$PY fgt_cli.py <fgt-ip> "get vpn ipsec tunnel summary" "get router info bgp summary"

# Reachability from the branch Ubuntu across the tunnel:
#   ssh straight into the branch Ubuntu on its own EIP, then ping
ssh -i /home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem ubuntu@<RemoteUbuntuPublicIP> \
  'ping -c 4 192.168.50.200; ping -c 4 192.168.100.200'
```

Healthy state looks like: each hub shows one `to-branch` tunnel with
`selectors(total,up): 1/1`; the remote FGT shows both `to-hub1` and `to-hub2`
up; all BGP neighbours in `Established` with prefix counts; and the branch
Ubuntu pings both App VPC Ubuntus with 0% loss.

Direct access to the remote-branch Ubuntu:
* The branch Ubuntu has its own Elastic IP (`RemoteUbuntuPublicIP`) and its
  subnet's default route (0.0.0.0/0) now points at the remote VPC's internet
  gateway, so you SSH straight to `ubuntu@<RemoteUbuntuPublicIP>` with the
  `ibnu-seoul` key - no jump via the branch FGT.
* SSH (port 22) on that VM is allowed only from `ssh_allowed_cidrs` in
  `terraform.tfvars` (currently `176.23.0.0/16`); anything outside is blocked at
  the security group.
* Branch-to-App-VPC reachability is preserved by more-specific routes in the
  branch private subnet route table (`192.168.50.0/24` and `192.168.100.0/24`
  -> branch FGT port2), so the Ubuntu still crosses the IPsec tunnel for the App
  VPCs while everything else goes out the IGW.
* Trade-off: the old branch FGT VIP port-forward (`<RemoteFGTIP>:2222`) no
  longer works for this VM - with the default route on the IGW its replies now
  leave with the Ubuntu's own EIP, making the VIP path asymmetric. Use the EIP.

The App VPC Ubuntus are still exposed through hub VIPs on `<FGTPublicIP>:2222`
(app1) and `<FGTPublicIP2>`/`:2223` (app2), subject to the hub port1 security
group. Their port-22 SGs stay open to 0.0.0.0/0 (only the remote Ubuntu was
restricted).

Helper scripts in the project dir:
* `fgt_cli.py <host> "cmd" ...` - run raw FortiOS CLI commands over SSH.
* `pingtest.py <host> <src> <dst> [count]` - `execute ping` from an FGT.
* `debugflow.py <host> <port>` / `sniff.py` - packet-trace debugging.

---

## STOP (tear everything down to save cost)

```bash
cd /home/ubuntu/projects/fgt-aa-ipsec-hub
terraform destroy -auto-approve
```

This deletes **all** billable resources: the 3 FortiGates, the 3 Ubuntu VMs,
the 4 VPCs, the Transit Gateway + attachments/peers, all ENIs, EIPs, subnets,
route tables, security groups, and the IAM role/profile. Nothing in this stack is
intentionally kept running between sessions.

Confirm it is gone:

```bash
terraform state list          # should print nothing
terraform output              # should be empty
```

The Terraform code and the FortiGate bootstrap templates stay in git, so the lab
can be rebuilt later with the START steps above. Add `-auto-approve` only after
you have reviewed the destroy plan once.

---

## Files

| File                                        | Purpose                                                        |
|---------------------------------------------|----------------------------------------------------------------|
| `versions.tf`, `provider.tf`                | Provider + version pins, AWS provider and random suffix        |
| `variables.tf`                              | All variables: VPC CIDs, FGT IPs, AMIs, sizes, PSK, ASNs       |
| `terraform.tfvars`                          | Our values: region, AZs, `c5.xlarge`, key name, admin port      |
| `vpc.tf`, `network.tf`                      | VPCs, subnets, route tables, SGs, EIPs, routes                 |
| `transitgwy.tf`                             | Transit Gateway, attachments, Connect peers, route props       |
| `fgt-hub1.tf`, `fgt-hub2.tf`                | The two hub FortiGate instances + ENIs                         |
| `fgt-remote.tf`                             | The remote-branch FortiGate instance + ENIs                    |
| `ubuntu.tf`                                 | The three Ubuntu test VMs, their SGs, remote-Ubuntu EIP        |
| `iamrole.tf`                                | IAM role/profile for the FortiGates (HA failover)              |
| `fgtvm.conf`, `fgtvm2.conf`, `fgt-remote.conf` | FortiGate cloud-init bootstrap (interfaces, GRE, BGP to TGW) |
| `provision_fgt.py`                          | Pushes IPsec phase1/2 + eBGP + policies after apply            |
| `fgt_cli.py`, `pingtest.py`, `debugflow.py`, `sniff.py` | Operational/diagnostic helpers                     |
| `output.tf`                                 | Terraform outputs (EIPs, instance IDs, VPC/Ubuntu IPs)         |

---

## Troubleshooting notes

* **`ModuleNotFoundError: No module named 'paramiko'`** - the project scripts
  need paramiko. Run them with
  `/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3`
  (it has paramiko installed); the plain `/usr/bin/python3` does not.
* **`ping` from a FortiGate sourcing a host IP shows 100% loss** - e.g. sourcing
  `172.16.0.100` on the remote FGT. That address belongs to the branch Ubuntu,
  not the FGT, so it is an invalid source and the ping fails. Test reachability
  from the Ubuntu VM itself (through the tunnel) instead.
* **App VPC VIPs unreachable from outside** - the hub FGT port1 security group
  may not allow your source IP. That is not a tunnel problem; check
  `get vpn ipsec tunnel summary` on the hubs first.
* **Branch Ubuntu not reachable on `<RemoteFGTIP>:2222`** - expected now. Its
  subnet default route goes to the IGW, so the FGT VIP port-forward is
  asymmetric; SSH to `<RemoteUbuntuPublicIP>` instead.
* **SSH to the branch Ubuntu times out** - confirm your source IP is inside
  `ssh_allowed_cidrs` in `terraform.tfvars`, and re-apply after changing it so
  the security group is updated.
* **Branch <-> App VPC traffic fails even though the tunnels and BGP are up** - the
  A/A hubs must run with asymmetric routing enabled. `fgtvm.conf` / `fgtvm2.conf`
  already set `config system settings` / `set asymroute enable`; if you built the
  hubs from an older bootstrap, set it live. Verify with `show system settings`.
  Without it, a branch flow that returns through the TGW VPC attachment on the other
  hub is dropped (reverse-path mismatch). Symptom: the FortiGate itself can ping the
  App VMs, but VMs/behind-FGT hosts cannot.
* **After any re-apply, re-run `provision_fgt.py`.** New EIPs mean the IPsec
  peer addresses and the remote-GW config must be rebuilt.
