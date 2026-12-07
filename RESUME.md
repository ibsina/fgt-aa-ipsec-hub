# FortiGate A/A hub + TGW Connect + Remote-Branch IPsec (Site-to-Site) — RESUME

## Project
Terraform project that extends Fortinet's `aws/8.0/transitgwyconnect` template:
- **Hub**: TWO *standalone* FortiGate-VMs (Active/Active, NO HA cluster) in a security VPC
  (10.0.0.0/24), each running GRE + eBGP into an AWS **Transit Gateway Connect** attachment.
- **App VPC1** (192.168.50.0/24) + **App VPC2** (192.168.100.0/24): each attached to the TGW,
  each with 1 free-tier Ubuntu VM (t3.micro) behind the FGTs.
- **remote-VPC** (172.16.0.0/24): simulates a remote branch ("Singtel"). One FortiGate +
  one Ubuntu VM behind it.
- **Site-to-Site IPsec**: the branch FGT builds TWO route-based IKEv2 IPsec tunnels — one to
  each hub FGT. **eBGP runs over the tunnels** (branch AS 65010 <-> hub AS 7115/7116).
- **Failover**: two independent tunnels + BGP sessions give automatic failover between the
  two A/A hub FGTs.

- Deployment dir: `/home/ubuntu/projects/fgt-aa-ipsec-hub`
- Region/AZs: ap-northeast-2, az1=2a, az2=2c. Key pair: `ibnu-seoul` (~/ibnu-seoul.pem).
- Plan: 112 resources on first apply; drift-corrected to 98 managed after fixing App VPCs.
- Files: `*.tf`, `fgtvm.conf`/`fgtvm2.conf` (hub bootstrap), `fgt-remote.conf` (branch),
  `provision_fgt.py` (post-apply IPsec+BGP+VIP push), `fgt_cli.py` (ad-hoc CLI), `sniff.py`.

## Address plan
| Asset | Value |
|---|---|
| Hub FGT1 port1 (public, EIP) | 13.125.95.16  (10.0.0.5) |
| Hub FGT2 port1 (public, EIP) | 3.39.241.117  (10.0.0.70) |
| Branch FGT port1 (public, EIP) | 43.200.133.86 (172.16.0.5) |
| App VPC1 Ubuntu | 192.168.50.200 (behind FGTs) |
| App VPC2 Ubuntu | 192.168.100.200 (behind FGTs) |
| Branch Ubuntu | 172.16.0.100 (behind branch FGT) |
| IPsec tunnels | hub1 169.254.1.1 <-> 169.254.1.2 branch; hub2 169.254.1.5 <-> 169.254.1.6 branch |
| ASNs | TGW 64512, hub1 7115, hub2 7116, branch 65010 |

## VERIFIED WORKING (before external teardown)
- `terraform apply` succeeded (after fixing 2 gotchas below). All 3 FGTs reach boot state
  `ok/ok`; SSH (key auth) to all FGTs works; 3 new EIPs attached.
- **IPsec**: IKEv2 SAs established on both hub<->branch tunnels (and hub2<->branch);
  `get vpn ipsec tunnel summary` shows selectors 1/1 + traffic.
- **eBGP Established** on ALL sessions:
  - hub1(7115) <-> branch(65010): up, prefixes exchanged
  - hub2(7116) <-> branch(65010): up
  - hub1/hub2 <-> TGW(64512): Established, 2 prefixes (App VPC CIDs learned)
- **End-to-end routing proven** (FortiGate-origin `execute ping`, 0% packet loss):
  - branch FGT -> 192.168.50.200 (App VPC1): 0% loss (path: IPsec -> hub -> TGW -> App)
  - branch FGT -> 192.168.100.200 (App VPC2): 0% loss
  - hub1 -> 172.16.0.100 (branch Ubuntu): 0% loss (path: TGW -> hub -> IPsec)
- Branch Ubuntu reachable for SSH via the branch FGT VIP: `ssh -p 2222 ubuntu@43.200.133.86`.

## NOT yet completed
- Literal Ubuntu-to-Ubuntu ping (needs SSH into the App VPC Ubuntus).
- Failover test (stop hub1 FGT; confirm remote<->app shifts to hub2).

## Open issue
App-VPC Ubuntu management access: a hub-FGT VIP port-forward whose egress is the GRE/TGW
interface (`tgwc`) does NOT forward (the branch FGT's VIP over port2 works fine). The hub
FGT also cannot `execute ping` the App Ubuntus directly, even though it forwards the branch's
transit traffic to them. Workaround attempted: App-Ubuntu VIPs on the branch FGT (2322/2323)
over the IPsec path. Work left: finish verifying that path, or add an IGW (region IGW quota
is 5; 2 are in use by other VPCs so only limited headroom).

## Update (direct SSH to the remote-branch Ubuntu)
The remote-VPC Ubuntu now gets its own EIP and its subnet's default route (0.0.0.0/0) points
to the remote IGW, so it is reachable directly with no jump through the FGT VIP. Port 22 is
restricted to `ssh_allowed_cidrs` (terraform.tfvars). Branch->App-VPC reachability is kept
via explicit routes (192.168.50.0/24, 192.168.100.0/24 -> branch FGT port2) added to the
branch private route table, since the default route no longer goes through the FGT. The old
`<RemoteFGTIP>:2222` VIP path to this VM is now asymmetric and stops working. See README.

## Gotchas hit (fix in the .tf / script)
1. **FortiGate A/A hubs need `set asymroute enable`** (`config system settings`). Without
   it, branch<->App-VPC flows fail: the request can arrive on one hub while the reply comes
   back via the TGW VPC attachment, and FortiOS's reverse-path check drops it. Symptom: the
   hub FGT can `execute ping` the App VM (0% loss) but the branch FGT / branch Ubuntu cannot.
   Baked into `fgtvm.conf` / `fgtvm2.conf`.
2. **Don't duplicate TGW default route-table association/propagation.** The template sets
   `transit_gateway_default_route_table_association`/`..._propagation = true` on the
   attachments AND had explicit `aws_ec2_transit_gateway_route_table_association`/
   `_propagation` resources for the same targets; applying both fails with
   `Resource.AlreadyAssociated` / `TransitGatewayRouteTablePropagation.Duplicate`. The
   explicit duplicates were removed from `transitgwy.tf`.
3. **EC2 Internet Gateway quota = 5/region** and 2 were pre-existing -> cannot add an IGW to
   both App VPCs. Dropped App-VPC IGWs; App Ubuntus sit in the private (TGW) subnets.
4. **AWS reserves the first 4 IPs** of every subnet -> FGT port2 IP must not be .65-.67.
5. **FortiOS IPsec tunnel interfaces require a /32 IP** (`set ip x.x.x.x 255.255.255.255`),
   and the phase1 needs `set net-device enable` or the tunnel takes no IP and BGP stays Idle.
6. **FortiGate VIP on AWS must use `extip 0.0.0.0`** (the EIP is 1:1 NAT'd to the private IP;
   the firewall only sees the private destination). Using the public EIP makes the VIP never match.
7. VIP port-forward policy `service` must match the **external** port (or `ALL`), not `SSH`.
8. **Remote-branch Ubuntu direct SSH**: its subnet default route is the IGW and it has its own
   EIP; port 22 is restricted to `ssh_allowed_cidrs`. The old FGT VIP path to it is now
   asymmetric and no longer used.

## Teardown / redeploy
- Redeploy: `cd /home/ubuntu/projects/fgt-aa-ipsec-hub && terraform apply -auto-approve`,
  then `python3 provision_fgt.py` (use the tools python that has paramiko).
- Teardown: `terraform destroy -auto-approve`.

## STATUS: an EXTERNAL `terraform destroy` (parallel Hermes session, 2026-12-06 06:59Z)
## terminated all 6 instances mid-session. Confirm intent before redeploying.
