# FortiGate A/A hub + TGW Connect + Remote-Branch IPsec (Site-to-Site) — RESUME

## Project
Terraform project that extends Fortinet's `aws/8.0/transitgwyconnect` template:
- **Hub**: TWO *standalone* FortiGate-VMs (Active/Active, NO HA cluster) in a security VPC
  (10.0.0.0/24), each running GRE + eBGP into an AWS **Transit Gateway Connect** attachment.
  The two hubs additionally run **FGSP** session sync (see below).
- **App VPC1** (192.168.50.0/24) + **App VPC2** (192.168.100.0/24): each attached to the TGW,
  each with 1 Ubuntu VM (t3.micro) behind the FGTs.
- **remote-VPC** (172.16.0.0/24): simulates a remote branch ("Singtel"). One FortiGate +
  one Ubuntu VM behind it.
- **Site-to-Site IPsec**: the branch FGT builds TWO route-based IKEv2 IPsec tunnels — one to
  each hub FGT. **eBGP runs over the tunnels** (branch AS 65010 <-> hub AS 7115/7116).
- **Failover**: two independent tunnels + BGP sessions give automatic failover between the
  two A/A hub FGTs.

- Deployment dir: `/home/ubuntu/projects/fgt-aa-ipsec-hub`
- **Region/AZs: ap-southeast-5 (Malaysia), az1=5a, az2=5c. Key pair: `isina-key-my`
  (private key `isina-key-my.pem` copied into this project dir).** The region/key were
  retargeted from the earlier ap-northeast-2/Seoul + `ibnu-seoul` deployment on 2026-12-08.
- Plan: 98 managed resources.
- Files: `*.tf`, `fgtvm.conf`/`fgtvm2.conf` (hub bootstrap + FGSP), `fgt-remote.conf` (branch),
  `provision_fgt.py` (post-apply IPsec+BGP+VIP push), `fgt_cli.py` (ad-hoc CLI), `sniff.py`.

## Address plan (Malaysia deployment, 2026-12-08)
| Asset | Value |
|---|---|
| Hub FGT1 port1 (public, EIP) | 43.217.194.200 (10.0.0.5) |
| Hub FGT2 port1 (public, EIP) | 56.69.9.36 (10.0.0.70) |
| Branch FGT port1 (public, EIP) | 56.69.218.176 (172.16.0.5) |
| App VPC1 Ubuntu | 192.168.50.200 (behind FGTs) |
| App VPC2 Ubuntu | 192.168.100.200 (behind FGTs) |
| App VPC2 subnet / Ubuntu / TGW att | in az2 = ap-southeast-5c (same AZ as FGT2 hub); App VPC1 stays in az1 |
| Branch Ubuntu | 172.16.0.100 (behind branch FGT; own EIP 56.69.58.232) |
| IPsec tunnels | hub1 169.254.1.1 <-> 169.254.1.2 branch; hub2 169.254.1.5 <-> 169.254.1.6 branch |
| Hub port3 (FGSP sync) | hub1 10.0.0.54 (10.0.0.48/28), hub2 10.0.0.118 (10.0.0.112/28) |
| ASNs | TGW 64512, hub1 7115, hub2 7116, branch 65010 |
| Instance IDs | hub1 i-0db59fb5b3b5c7417, hub2 i-0c3022fc421be9b08, branch i-0ca1e502597d9816e, AppVPC1 Ubuntu i-07fe50166a3dd3c57, AppVPC2 Ubuntu i-06d6278b3d16e1c54, branch Ubuntu i-00a3e0523dedcd481 |

## VERIFIED WORKING (2026-12-08, ap-southeast-5)
- `terraform apply`: **98 added, 0 changed, 0 destroyed**. All 3 FGTs boot ok, SSH (key
  auth, `isina-key-my.pem`) works, GUI 200 on :8443.
- **IPsec**: `to-branch` tunnels up 1/1 on both hubs; on the branch both `to-hub1` and
  `to-hub2` SAs established.
- **eBGP Established** on ALL sessions (after ~1 min convergence):
  - hub1(7115) <-> branch(65010): up, PfxRcd 4
  - hub2(7116) <-> branch(65010): up, PfxRcd 6 (shows "Connect, never" for the first ~1 min
    after tunnel bring-up — convergence, not a fault; re-check before acting)
  - hub1/hub2 <-> TGW(64512): Established, 2 prefixes each (App VPC CIDs)
- **End-to-end routing proven** (FortiGate-origin `execute ping`, 0% packet loss):
  - branch FGT -> 192.168.50.200 (App VPC1): 0% loss (path: IPsec -> hub -> TGW -> App)
  - branch FGT -> 192.168.100.200 (App VPC2): 0% loss
- **FGSP session sync ACTIVE** (the new feature on this build):
  - `show system standalone-cluster`: group-id 1 + cluster-peer (hub1 peerip 10.0.0.118,
    hub2 peerip 10.0.0.54) on both hubs.
  - `get system ha status`: Mode Standalone, `ses_pickup: enable`.
  - `diagnose sys session sync` after driving traffic: create/update counters > 0 and
    `udp pkts send/recv` > 0 on BOTH hubs.
  - `diagnose sys session list` shows synced/syn_ses sessions on BOTH hubs (5 on hub1,
    7 on hub2 in the check) — sessions created on one hub appear on the peer.

## NOT completed / known nuances
- Literal Ubuntu-to-Ubuntu ping not done (App-VPC Ubuntus have no reachable mgmt path from
  this host; the branch Ubuntu EIP is restricted to `ssh_allowed_cidrs`=176.23.0.0/16, which
  excludes the Hermes host egress IP). FGT-origin pings are the end-to-end proof instead.
- **FGT-origin `execute ping <branch-host>` (hub -> 172.16.0.100) reads 100% loss.** This is
  a local-out/self-traffic policy nuance, not a data-plane fault: the branch-side ping the
  other way works, and the return path of branch->App traffic (App -> hub -> IPsec -> branch)
  already traverses the same hub->branch forwarding. No `to-branch -> self` policy exists on
  the hubs. Left as-is.
- `terraform plan` shows 2 resources to change: `aws_instance.fgtvm` / `fgtvm2` `user_data`
  (the FGSP peer-route block was added to `fgtvm.conf`/`fgtvm2.conf` *after* apply and applied
  live over CLI instead). Benign; a future apply would stop/start the two hubs to write the
  new user_data. The running config already matches.

## Fast-failover tuning (one hub down) — DONE and MEASURED
Applied to all three FGTs (hubs via `fgtvm*.conf`; tunnels + branch BGP via `provision_fgt.py`):
- phase1: `set dpd on-demand`, `set dpd-retrycount 2`, `set dpd-retryinterval 2` (was `on-idle`
  3x20s — a tunnel carrying traffic never probed a dead peer).
- BGP global: `set keepalive-timer 1`, `set holdtime-timer 3` (was 60/180; per-neighbor
  hold/connect were the 4294967295 "unlimited" sentinel). This also drives the hub<->TGW
  hold down to 3s (TGW Connect default is 10/30; AWS takes the LOWER proposed hold, so the
  FGT value wins). BGP timers only renegotiate on session RESET - force with
  `execute router clear bgp ip <neighbor>` after changing, then confirm with
  `get router info bgp neighbor <ip>` (`hold time is 3`). AWS recommends 10/30 for
  stability; 3 is aggressive, raise toward 6-9 if the overlay flaps.
- End-to-end (branch FGT ping to App VM, active hub stopped): outage ~14s at hold 3 vs
  ~19-21s at hold 9. Breakdown: branch switch ~3-5s; AWS TGW marks the peer down ~5s (hold 3);
  then ~10s of AWS-internal TGW route convergence before the round trip resumes. That last
  ~10s is NOT BGP-timer-bound and not tunable from our side (TGW Connect has no BFD).

Measured (hub1 EC2 stopped out-of-band, branch polled every ~3s):
- hub1 stops answering ~07:18:52 -> BGP to hub1 Idle 07:18:56 -> `to-hub1` tunnel down (DPD)
  07:18:57 -> branch route to App VPCs switched to hub2 and branch->App ping 0% loss.
- **~4-5s** to detect + fail over. DPD on-demand fires first; the 9s BGP hold is the backstop.
- Verified the settings persist across a hub stop/start (hub1 restarted, hold still 9s).
- Optional next step for sub-second: BFD for BGP (`config router bgp`/`config neighbor`/
  `set bfd enable`). Not enabled.

## Post-Quantum Cryptography (PQC) — implemented, runtime-verify on redeploy
`provision_fgt.py` now sets, on BOTH ends of every branch<->hub tunnel (phase1 + phase2):
`set addke1 ml-kem-1024` (FIPS 203 hybrid KE, RFC 9370) and `set childless-ike enable` on the
phase1 (RFC 6023). Verify after a redeploy: `diagnose vpn ike gateway list` shows
`PQC-KEM (IKE): yes`. QKD (the hybrid-QKD half of the Fortinet doc) is NOT configured - it
needs an external QKD system (`config vpn qkd`), which this lab lacks.

## TCP-AO (RFC 5925) for branch<->hub BGP - applied + verified
`provision_fgt.py` creates a `router key-chain "bgp-ao"` (cmac-aes128, key-string
`Fortinet_BGP_AO_2026!`, accept/send lifetimes) on all 3 FGTs and sets
`set auth-options "bgp-ao"` on each branch<->hub neighbor. NO `set password` anywhere -> no
MD5 fallback (FortiOS hides auth-options if MD5 is set). Verified live:
`diagnose sys tcp-auth-options` shows `alg=2(aes128)` per session on all 3 FGTs, and
`grep -c 'set password'` = 0. The key-chain key MUST include accept-lifetime/send-lifetime or
FortiOS discards it.

## IPsec X.509 (signature) auth - applied + verified
The branch<->hub tunnels now use IKEv2 **signature (certificate) auth**, not PSK:
`provision_fgt.py` creates `user peer "fgt-peer"` (ca Fortinet_CA) and each phase1 sets
`set authmethod signature` + `set certificate "Fortinet_Factory"` + `set peer "fgt-peer"`
(no psksecret). Verified: `diagnose vpn ike gateway list` shows `peer-id-auth: yes` with the
peer's cert subject, tunnels 1/1, BGP up, PQC still on. Uses Fortinet's built-in factory PKI;
`gen-certs.sh` generates a custom CA + leaf certs (certs/, gitignored) for the SCP/TFTP import
variant.

## Gotchas hit (fix in the .tf / script / conf)
1. **FGSP needs hub-to-hub L3 reachability on the peer link.** The template puts hub1 in the
   az1 subnets and hub2 in the az2 subnets, so their port3 interfaces are in *different* /28s
   (10.0.0.48/28 vs 10.0.0.112/28) with no route between them — FGSP heartbeat/session-sync
   fell to the port1 default route and never reached the peer (no sessions synced,
   `number of member: 0`). Fix: add a static route on each hub to the peer's port3 subnet via
   its own port3-subnet VPC router — hub1 `10.0.0.112/28 via 10.0.0.49 dev port3`, hub2
   `10.0.0.48/28 via 10.0.0.113 dev port3`. Baked into both bootstraps (`edit 5`).
2. **FGSP config sync vs session sync.** Only session sync is wanted. Enabling
   `standalone-config-sync` would push one hub's config onto the other and destroy the
   deliberately different per-unit config (ASN 7115 vs 7116, own GRE/TGW endpoints). Left off.
3. **FortiGate A/A hubs need `set asymroute enable`** (`config system settings`). Without it
   branch<->App-VPC flows fail (request arrives on one hub, reply returns via the TGW VPC
   attachment; FortiOS's reverse-path check drops it). Baked into both bootstraps.
4. **AWS EC2 key-pair fingerprint = SHA1 of the PKCS#8 DER private key** (NOT the SSH-format
   MD5/SHA1). Verify a .pem belongs to a key pair with
   `openssl pkcs8 -topk8 -nocrypt -outform DER -in <key>.pem | openssl sha1` (colonise, compare
   to `describe-key-pairs ... KeyFingerprint`). `isina-key-my.pem` matches
   `7ab3c99998343daef1c2f42bf52a6f3750e096bd`.
5. **Regional EIP quota was exactly full.** The stack needs 4 EIPs; the region already held 1
   unrelated EIP and the quota is 5 (1+4=5). Allocating a 5th fails with
   `AddressLimitExceeded`. Free/raise the quota before adding EIPs in this region.
6. **Don't duplicate TGW default route-table association/propagation.** The attachment flags
   and explicit `aws_ec2_transit_gateway_route_table_association/_propagation` resources must
   not both own the same relationship (fails `Resource.AlreadyAssociated` /
   `TransitGatewayRouteTablePropagation.Duplicate`). Already reconciled in `transitgwy.tf`.
7. **AWS reserves the first 4 IPs** of every subnet -> FGT port2 IP must not be in .base+0..3.
8. **FortiOS IPsec tunnel interfaces require a /32 IP** (`set ip x.x.x.x 255.255.255.255`) and
   `set net-device enable` on the phase1, else the tunnel takes no IP and BGP stays Idle.
9. **FortiGate VIP on AWS must use `extip 0.0.0.0`** (the EIP is 1:1 NAT'd to the private IP)
   and the port-forward policy `service` must match the *external* port (or ALL), not SSH.
10. **Remote-branch Ubuntu direct SSH**: its subnet default route is the IGW and it has its
    own EIP; port 22 is restricted to `ssh_allowed_cidrs`. The old FGT VIP path to it is
    asymmetric and no longer used.

## Teardown / redeploy
- Redeploy: `cd /home/ubuntu/projects/fgt-aa-ipsec-hub && terraform apply -auto-approve`,
  then run `provision_fgt.py` (use the Hermes tools python — it has paramiko), then verify
  FGSP + the hub port3 route (`get router info routing-table all | grep 10.0.0.`).
- Teardown: `terraform destroy -auto-approve` (~12 min; 98 resources; the TGW + ENI detaches
  are the long pole). No EIPs are left behind (the 1 unrelated pre-existing EIP stays).
- Python with paramiko:
  `/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3`.

## API access + certificate-rotation tooling (added 2026-12-08)
- REST API users: **hub1 and the branch have `admin-api`** (token in
  `fortigate-api/devices.json`, which is gitignored); **hub2 has none yet** — add one with
  `fortigate-api/tools/fgt_api_user.py` before automating hub2.
- `fortigate-api/docs/ROTATE-IPSEC-CERT.md` + `examples/rotate-ipsec-cert.sh`: rotate the
  certificate an IPsec phase1 authenticates with. The script reads the live phase1, the
  `user peer` it points at and that peer's CA, snapshots the phase1 fields, and supports
  `--snapshot-only` / `--dry-run` / `--rollback <snapshot>` / `--retire-old`.
- The tunnels authenticate with the built-in `Fortinet_Factory` cert + the `fgt-peer` user peer
  (CA `Fortinet_CA`). The local certs on hub1 (`vpn-cert-2026`, `vpn-cert3-2026`) are
  **CA:TRUE with no keyUsage**, so FortiOS never offers them as IPsec certificates — rebuild
  them as leaves (see the doc's Step 1 trap) before any rotation.
- **DEMO SCRIPT (2026-12-09):** `fortigate-api/test-cert-rotate/demo-cert-rotate.py` runs the whole
  flow live on all units. `--all --commit` installs one shared demo CA + per-unit leaves and flips
  every phase1, leaving every VPN on the new cert (writes `demo-commit-<ts>.snapshot.json`; undo with
  `--restore <that file>`). `fortiapi.py` retries the transient "Remote end closed connection" drops
  (FortiOS reloads mgmt daemons when a peer CA / phase1 cert changes).
- **LOW-DOWNTIME ROLLING (2026-12-09):** `--persist-ca` keeps the CA in `test-cert-rotate/demo-ca/`
  (gitignored) and reuses it, so later runs only swap a *leaf* (peer trust never moves). `--rolling`
  rotates targets one at a time, waiting for each unit's VPN before the next:
  `demo-cert-rotate.py --rolling --persist-ca hub1 hub2`. Measured with `fgt_ping.py` (full-window
  pinger — `fgt_cli.py` truncates a long ping): the branch->App ping lost a single ~5 s gap at the
  hub1 rekey and 0 at hub2. Tighten DPD (retrycount 1 / retryinterval 1) or add BGP multipath to
  close that gap.
- **BGP ECMP (2026-12-09):** `set ebgp-multipath enable` (+ ibgp) applied LIVE to all three FGTs and
  baked into `provision_fgt_api.py`. The branch now installs BOTH App-VPC prefixes via `to-hub1`
  (169.254.1.1) AND `to-hub2` (169.254.1.5), priority 1 each. NOTE: it does **not** remove the
  cert-roll blip — during a phase1 cert change the tunnel interface stays UP (only the IKE SA
  renegotiates), so the branch keeps hashing into it; measured ~7 pkts lost at the first hub's rekey,
  ~1 at the second. For a genuinely lossless roll, tighten DPD (retrycount 1 / retryinterval 1) so
  the branch abandons the rekeying path in ~1-2 s. (Also seen: hub2's second TGW BGP peer
  169.254.102.3 is `never Connect` while .2 is up — the path works via .2; worth a look.)
- **CURRENT LAB STATE (2026-12-09 04:22 UTC):** all 4 VPNs UP on the persistent CA
  `demo-rotation-ca`; hubs authenticate with `demo-leaf-hub{1,2}-20261209042158`, the branch with
  `demo-leaf-remote-20261209034128` (untouched by the rolls). Undo to the factory PKI:
  `demo-cert-rotate.py --restore fortigate-api/test-cert-rotate/demo-commit-20261209042158.snapshot.json`
  (then delete `test-cert-rotate/demo-ca/`).

## [SUPERSEDED] STATUS: TORN DOWN 2026-12-08 15:2x UTC (destroy-20261208-1516.log) - 98 destroyed,
## "Destroy complete! Resources: 98 destroyed." Verified afterwards in ap-southeast-5: state = 0
## resources, 0 EIPs (all 4 released), only the default VPC left, TGW `deleted`, all 6 instances
## `terminated`, no orphan EBS volumes. Region is clean; nothing here is billing.
##
## REDEPLOY TOMORROW (one pass, ~20 min; EIPs are NEW every time):
##   1) cd /home/ubuntu/projects/fgt-aa-ipsec-hub && terraform apply -auto-approve
##      (98 resources; the two TGW Connect peers are created LAST, ~8-10 min in - not a hang)
##   2) /home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3 provision_fgt.py
##      (re-pushes IPsec + BGP + VIPs, because the peer public IPs are new; ~6 min)
##   3) fix the App-VM web servers, which lose the first-boot race (their outbound path needs the
##      TGW Connect peers): terraform apply -auto-approve -replace=aws_instance.app1ubuntu
##      -replace=aws_instance.app2ubuntu
##   4) verify: hub1 `http://<HubFGT1-EIP>:8081` / `:8082` -> 200; branch FGT ping
##      192.168.50.200 + 192.168.100.200 = 0% loss; BGP Established on all units;
##      PQC `PQC-KEM (IKE): yes`; X.509 `peer-id-auth: yes`; TCP-AO `alg=2(aes128)`;
##      FGSP `diagnose sys session sync` counters moving.
##   5) update fortigate-api/devices.json with the new EIPs (it holds the current hub1/branch
##      API tokens) and re-mint an api-user on hub2 if the API is needed there.
##
## Last full verified state (2026-12-08 13:16 UTC, apply-20261208-1316.log): 98 added, 0 changed,
## 0 destroyed; plan = No changes; all 3 FGTs `ok ok`; provision-1328.log re-pushed config:
## - IPsec: hub1 `to-branch` + hub2 `to-branch` 1/1 up; branch `to-hub1` + `to-hub2` up.
##   PQC: `PQC-KEM (IKE): yes`, `PQC-KEM (all IPsec): yes`. X.509: `peer-id-auth: yes`.
## - eBGP Established everywhere: hub1<->branch PfxRcd 6, hub2<->branch 4,
##   hub1/hub2<->TGW (169.254.120.2/.3, 169.254.102.2/.3) 2 each, branch 2 per tunnel.
## - BGP TCP-AO: `diagnose sys tcp-auth-options` -> `send-id=1 recv-id=1 alg=2(aes128)`
##   on all three FGTs.
## - FGSP session sync: hub1 send=1008/recv=66, hub2 send=68/recv=1012 udp pkts;
##   create counters mirrored (326 vs 328), `nCfg_sess_sync_num=5` on both.
## - End-to-end: branch FGT `execute ping 192.168.50.200` and `...100.200` = 0% loss.
## - Web pages: http://43.217.194.200:8081 -> 200 (App VPC1), :8082 -> 200 (App VPC2).
## Orphaned IAM roles from past applies (cost nothing): fgthaiamrole{fym,iow,jdx,wuz,zax}
## + matching fgtiamhaprofile* profiles (same list as before this deployment).

---

## STATUS: REDEPLOYED + VERIFIED 2026-12-09 ~01:2x UTC (ap-southeast-5) - LIVE
- `terraform apply`: **98 added, 0 changed, 0 destroyed** (apply-redeploy-20261209-0122.log).
- `provision_fgt.py` re-pushed IPsec + BGP + FGSP + VIPs (provision-redeploy-20261209-0122.log).
- App VMs re-created (`-replace=aws_instance.app1ubuntu/app2ubuntu`) to clear the first-boot
  web-server race.
- Helper: `./run-redeploy.sh` chains apply -> provision -> App-VM replace in one pass.

New EIPs this deploy (devices.json + README addresses are updated):
- hub1 **56.68.62.123** (port3 10.0.0.54) · hub2 **56.69.104.84** (port3 10.0.0.118) · branch FGT **43.217.60.172**
- branch Ubuntu 56.69.168.127 (172.16.0.100); App VPC1 192.168.50.200; App VPC2 192.168.100.200
- TGW tgw-01154e793764830fa; hub VPC vpc-09cdeccbfa40adce4

VERIFIED:
- All 3 FGTs `describe-instance-status` = ok ok.
- IPsec: hub1/hub2 `to-branch` 1/1; branch `to-hub1` + `to-hub2` 1/1 (selectors up).
- eBGP Established: branch<->hub1 (PfxRcd 2), branch<->hub2 (2), each hub<->TGW (2 each).
- End-to-end: branch FGT `execute ping 192.168.50.200` and `192.168.100.200` = **0% loss**.
- PQC `PQC-KEM (IKE): yes` / `PQC-KEM (all IPsec): yes`; X.509 `peer-id-auth: yes`;
  TCP-AO `diagnose sys tcp-auth-options` -> `alg=2(aes128)` on hub1.
- FGSP: hub2 `diagnose sys session sync` recv create=134, udp recv=492, `peerip=10.0.0.54`.
- Web VIPs http://56.68.62.123:8081 -> 200, :8082 -> 200; FGT GUI 8443 -> 200.

REST API (new): api-user `hermes-api` (super_admin, trusthost `54.180.138.29/32` = Hermes host
egress) minted on all 3 with `tools/fgt_gen_token.py` (instance-ID as admin password).
**Auth: use the `Authorization: Bearer <token>` header; `?access_token=` returns 401 on v8.0.2.**
Tokens live in `fortigate-api/devices.json` (gitignored).
