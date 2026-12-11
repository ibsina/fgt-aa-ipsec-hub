# Deploying the FGT A/A IPsec Hub lab into another AWS account

Target scenario: a **different AWS account that only has `PowerUserAccess`**, where you
run Terraform from an **Ubuntu jumphost EC2 VM** inside that account.

This document gives you (1) what the stack builds, (2) exactly which IAM permissions the
jumphost identity must have and which ones `PowerUserAccess` does **not** provide,
(3) jumphost setup, (4) the config edits for the new account/region, and (5) deploy /
verify / teardown steps with the known gotchas.

Project: `git@github.com:ibsina/fgt-aa-ipsec-hub.git` (private).
Original working dir on the Hermes host: `/home/ubuntu/projects/fgt-aa-ipsec-hub`.

---

## 0. TL;DR checklist

| # | Item | Why it matters |
|---|------|----------------|
| 1 | `PowerUserAccess` + the extra IAM policy in §2.2 attached to the jumphost identity | `PowerUserAccess` denies **all** `iam:*` except `CreateServiceLinkedRole` / `DeleteServiceLinkedRole` / `ListRoles`; the stack creates an IAM role + instance profile |
| 2 | Account **subscribed** to the FortiGate-VM (PAYG) AWS Marketplace listing in that region | otherwise `RunInstances` fails `OptInRequired` — and no IAM change fixes that (§2.4) |
| 3 | ≥ 4 free Elastic IPs in the region | default quota is 5 per region; the stack needs 4 (§2.5) |
| 4 | EC2 key pair existing **in that region**, private key copied to the jumphost | key pairs are per-region; no key pair = no SSH to the FortiGates |
| 5 | `variables.tf` AMI map has an entry for the target region | FortiGate AMI IDs are region-specific (§4.1) |
| 6 | `ssh_allowed_cidrs` in `terraform.tfvars` set to the jumphost egress IP/CIDR | variable has no default; `apply` fails without it |
| 7 | Solar/local Terraform state — keep the jumphost (or add a backend) | state is a local file; lose the VM and you cannot destroy cleanly (§4.4) |

---

## 1. What the stack builds

`terraform apply` creates **98 managed resources** (`plan: 98 to add`):

| Family | Resources |
|--------|-----------|
| FortiGate-VM instances | 3 × EC2 (`FortiGate-Hub-AA-1`, `FortiGate-Hub-AA-2`, `FortiGate-Remote-Branch`), 30 GB data disk each, PAYG licence baked in |
| Ubuntu test VMs | 3 × EC2 (`Ubuntu-AppVPC1`, `Ubuntu-AppVPC2`, `Ubuntu-RemoteBranch`) running `app-web.sh` (nginx landing page) |
| VPCs / subnets | 4 VPCs (hub, app1, app2, remote branch), 11 subnets |
| Networking | 2 IGWs, 7 route tables, ~10 route-table associations, ~6 routes, 4 security groups |
| ENIs | 8 × `aws_network_interface`, SG attachments, attachments to instances |
| Elastic IPs | 4 × EIP (hub1, hub2, branch FGT, branch Ubuntu) |
| Transit Gateway | 1 × TGW (+ TGW CIDR block `1.0.0.0/24`), 3 × VPC attachments, 1 × Connect attachment, 2 × Connect peers (BGP 7115 / 7116), 1 × route table, associations + propagations |
| IAM | 1 × role `fgthaiamrole<3-rand>` (always), 1 × inline policy, 1 × instance profile `fgtiamhaprofile<3-rand>`; plus `fgtiamrole<rand>` / `fgtiamprofile<rand>` / S3 bucket + objects **only if** `bucket = true` (default `false`) |

Address plan (defaults in `terraform.tf`):

| Asset | Value |
|---|---|
| Hub FGT1 port1 / port2 / port3 | 10.0.0.5 / 10.0.0.21 / 10.0.0.54 |
| Hub FGT2 port1 / port2 / port3 | 10.0.0.70 / 10.0.0.86 / 10.0.0.118 |
| Branch FGT port1 / port2 | 172.16.0.5 / 172.16.0.68 |
| App VPC1 / App VPC2 / remote VPC | 192.168.50.0/24 / 192.168.100.0/24 / 172.16.0.0/24 |
| App VPC Ubuntus | 192.168.50.200, 192.168.100.200 |
| Branch Ubuntu | 172.16.0.100 (own EIP) |
| IPsec tunnels | hub1 169.254.1.1↔.2 branch, hub2 169.254.1.5↔.6 branch |
| ASNs | TGW 64512, hub1 7115, hub2 7116, branch 65010 |

Services exercised: EC2 (VPC/ENI/SG/EIP/instances/volumes), Transit Gateway (+ Connect),
IAM, and (only with `bucket = true`) S3 + a VPC endpoint. **No Route 53, no Load
Balancer, no KMS, no CloudWatch, no CloudFormation, no Organizations.**

---

## 2. IAM permissions

### 2.1 What `PowerUserAccess` already covers

`PowerUserAccess` (v12) is:

```json
[ { "Effect": "Allow", "NotAction": ["iam:*","organizations:*","account:*"], "Resource": "*" },
  { "Effect": "Allow", "Action": [
      "account:GetAccountInformation","account:GetGovCloudAccountInformation","account:GetPrimaryEmail",
      "account:ListRegions","iam:CreateServiceLinkedRole","iam:DeleteServiceLinkedRole",
      "iam:ListRoles","organizations:DescribeEffectivePolicy","organizations:DescribeOrganization"],
    "Resource": "*" } ]
```

So everything the lab needs in **EC2, Transit Gateway, S3, Service Quotas and STS**
(`sts:GetCallerIdentity`, `ec2:Describe*`, `ec2:RunInstances`, all `ec2:Create*/Delete*`
for VPC/ENI/SG/EIP/instances, all `ec2:*TransitGateway*`, `ecr`-free public registry
access, `s3:*`, `servicequotas:GetServiceQuota`) is already allowed.

Bonus: the Transit Gateway service-linked role `AWSServiceRoleForVPCTransitGateway`
(auto-created on the first VPC attachment) needs `iam:CreateServiceLinkedRole` —
**already in the allow list**, so no gap there.

### 2.2 The gap: the stack creates IAM — attach this inline policy

`iamrole.tf` always creates `aws_iam_role.fortigateha`, `aws_iam_role_policy.fortigate-ha-iam_role_policy`
and `aws_iam_instance_profile.fortigateha`, and the three FortiGate instances are launched
with `iam_instance_profile = ...` — which requires **`iam:PassRole`**. `PowerUserAccess`
denies all of that.

Attach this inline policy **in addition to** `PowerUserAccess` (replace `<ACCOUNT_ID>`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "FortiGateLabRoles",
      "Effect": "Allow",
      "Action": [
        "iam:CreateRole",
        "iam:GetRole",
        "iam:DeleteRole",
        "iam:UpdateAssumeRolePolicy",
        "iam:PutRolePolicy",
        "iam:GetRolePolicy",
        "iam:DeleteRolePolicy",
        "iam:ListRolePolicies",
        "iam:ListAttachedRolePolicies",
        "iam:ListInstanceProfilesForRole",
        "iam:ListRoleTags",
        "iam:TagRole",
        "iam:UntagRole"
      ],
      "Resource": [
        "arn:aws:iam::<ACCOUNT_ID>:role/fgthaiamrole*",
        "arn:aws:iam::<ACCOUNT_ID>:role/fgtiamrole*"
      ]
    },
    {
      "Sid": "FortiGateLabInstanceProfiles",
      "Effect": "Allow",
      "Action": [
        "iam:CreateInstanceProfile",
        "iam:GetInstanceProfile",
        "iam:DeleteInstanceProfile",
        "iam:AddRoleToInstanceProfile",
        "iam:RemoveRoleFromInstanceProfile",
        "iam:ListInstanceProfileTags",
        "iam:TagInstanceProfile",
        "iam:UntagInstanceProfile"
      ],
      "Resource": [
        "arn:aws:iam::<ACCOUNT_ID>:instance-profile/fgtiamhaprofile*",
        "arn:aws:iam::<ACCOUNT_ID>:instance-profile/fgtiamprofile*"
      ]
    },
    {
      "Sid": "PassFortiGateProfileToEC2",
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": [
        "arn:aws:iam::<ACCOUNT_ID>:role/fgthaiamrole*",
        "arn:aws:iam::<ACCOUNT_ID>:role/fgtiamrole*"
      ],
      "Condition": { "StringEquals": { "iam:PassedToService": "ec2.amazonaws.com" } }
    }
  ]
}
```

Notes:
* `iam:ListInstanceProfilesForRole` is a **role**-scoped action — it is in the roles
  statement on purpose.
* `iam:GetRole` matters even though `iam:ListRoles` is allowed: the provider refreshes the
  role on every `plan`, and `ListRoles` alone is not enough.
* If you set `bucket = true`, also add `s3:*` on `arn:aws:s3:::ftnts3boot*` and the
  `fgtiamprofile*` / `fgtiamrole*` names (already covered above), plus
  `iam:PutRolePolicy` for that role.
* Symptom if missing: `AccessDenied ... iam:CreateRole`, `... iam:CreateInstanceProfile`
  or **`... not authorized to perform: iam:PassRole`** during `RunInstances`.

### 2.3 Which identity does the jumphost use?

Pick one — **option A is recommended**:

**A. EC2 instance role on the jumphost (recommended).** The **account admin** creates it
(the PowerUser cannot create IAM), e.g. role `fgtlab-jumphost-role`:

```json
{ "Version": "2012-10-17", "Statement": [{
    "Effect": "Allow", "Principal": { "Service": "ec2.amazonaws.com" }, "Action": "sts:AssumeRole" }] }
```

then attaches `arn:aws:iam::aws:policy/PowerUserAccess` **plus** the inline policy from
§2.2, and an instance profile of the same name. No credentials are stored on the VM — the
AWS provider picks them up from the instance metadata (leave `access_key` / `secret_key`
empty in `terraform.tfvars`, which is the default in the repo).

**B. IAM user with access keys.** Admin creates user `fgtlab-deploy` with the same two
policies, you write `~/.aws/credentials` on the jumphost and leave `access_key`/`secret_key`
empty in `terraform.tfvars` (the provider reads the profile). Less good: long-lived keys on
a VM.

**C. IAM Identity Center / assume-role profile.** Admin assigns a permission set that
contains `PowerUserAccess` + the §2.2 policy; on the jumphost run `aws configure sso` and
use `AWS_PROFILE=<name>` (or `aws sso login` first for role-chained creds).

### 2.4 Marketplace subscription — **not** an IAM problem

The FortiGate-VM AMIs are AWS Marketplace **PAYG** products (product code on the AMI,
`license_type = "payg"`). If the account has never subscribed to the FortiGate-VM PAYG
listing in that region, `terraform apply` dies at the first `RunInstances` with:

```
OptInRequired: In order to use this AWS Marketplace product you need to accept terms and subscribe.
```

Fix, before the first apply: open the FortiGate-VM (PAYG) product page in AWS Marketplace
from the new account and **Subscribe / Accept terms** for the target region. `aws-marketplace:ViewSubscriptions`
/ `Subscribe` are allowed by `PowerUserAccess`, but the subscription itself is a
console/EULA action — no CLI or IAM change substitutes for it. If you plan to deploy BYOL
instead (`license_type = "byol"` + licence files + `bucket = true`), no Marketplace
subscription is needed but you *do* need the BYOL `.lic` files and the S3 permissions.

### 2.5 Service quotas

* **EIPs: the stack needs 4.** Default EC2-VPC quota is **5 per region**; existing EIPs
  count against it. Check with
  `aws ec2 describe-addresses --region <REGION> --query 'length(Addresses)'` and
  `aws servicequotas get-service-quota --service-code ec2 --quota-code L-0263D0A3 --region <REGION>`.
  A request (`servicequotas:RequestServiceQuotaIncrease`) is allowed by `PowerUserAccess`.
  Symptom: `AddressLimitExceeded` during apply.
* **Instance types**: FortiGates use `var.size` (currently `t3.small` in `terraform.tfvars`;
  the README's `c5.xlarge` is stale), Ubuntus `t3.micro`. Ensure both types are offered in
  the chosen region/AZs (`t3.*` is not available in every AZ of every region).
* **Transit Gateway per region**: 5 default — fine for one lab.

### 2.6 Optional: no extra IAM at all (pre-created role + tiny TF patch)

If the target account **refuses** any additional IAM permissions, have the admin
pre-create the role + instance profile once (`fgthaiamrole-lab` / `fgtiamhaprofile-lab`,
trusting `ec2.amazonaws.com`, with the FortiGate runtime policy from `iamrole.tf`), then
patch the three instance definitions to reference it by name and skip creating it:

```hcl
# in fgt-hub1.tf, fgt-hub2.tf, fgt-remote.tf
iam_instance_profile = "fgtiamhaprofile-lab"
```

and set `count = 0` on `aws_iam_role.fortigateha`, `aws_iam_role_policy.fortigate-ha-iam_role_policy`
and `aws_iam_instance_profile.fortigateha` in `iamrole.tf`. `iam:PassRole` on that
pre-existing role is still required at `RunInstances` (grant it on
`arn:aws:iam::<ACCOUNT_ID>:role/fgthaiamrole-lab`).

### 2.7 Appendix: least-privilege alternative to `PowerUserAccess`

If the account owner will not grant `PowerUserAccess`, the following (EC2 + TGW + STS)
covers what the template calls, on top of §2.2:

```
ec2:Describe*               ec2:Get*                 ec2:CreateTags  ec2:DeleteTags
ec2:CreateVpc  ec2:DeleteVpc  ec2:ModifyVpcAttribute
ec2:CreateSubnet  ec2:DeleteSubnet  ec2:ModifySubnetAttribute
ec2:CreateInternetGateway  ec2:AttachInternetGateway  ec2:DetachInternetGateway  ec2:DeleteInternetGateway
ec2:CreateRouteTable  ec2:DeleteRouteTable  ec2:AssociateRouteTable  ec2:DisassociateRouteTable
ec2:CreateRoute  ec2:DeleteRoute  ec2:ReplaceRoute
ec2:CreateSecurityGroup  ec2:DeleteSecurityGroup  ec2:AuthorizeSecurityGroupIngress
ec2:AuthorizeSecurityGroupEgress  ec2:RevokeSecurityGroupIngress  ec2:RevokeSecurityGroupEgress
ec2:CreateNetworkInterface  ec2:DeleteNetworkInterface  ec2:ModifyNetworkInterfaceAttribute
ec2:AttachNetworkInterface  ec2:DetachNetworkInterface
ec2:AssignPrivateIpAddresses  ec2:UnassignPrivateIpAddresses
ec2:AllocateAddress  ec2:ReleaseAddress  ec2:AssociateAddress  ec2:DisassociateAddress
ec2:RunInstances  ec2:TerminateInstances  ec2:StartInstances  ec2:StopInstances
ec2:ModifyInstanceAttribute  ec2:CreateVolume  ec2:DeleteVolume  ec2:AttachVolume  ec2:DetachVolume
ec2:CreateTransitGateway  ec2:DeleteTransitGateway  ec2:ModifyTransitGateway
ec2:CreateTransitGatewayVpcAttachment  ec2:DeleteTransitGatewayVpcAttachment
ec2:CreateTransitGatewayConnect  ec2:DeleteTransitGatewayConnect
ec2:CreateTransitGatewayConnectPeer  ec2:DeleteTransitGatewayConnectPeer
ec2:CreateTransitGatewayRouteTable  ec2:DeleteTransitGatewayRouteTable
ec2:AssociateTransitGatewayRouteTable  ec2:DisassociateTransitGatewayRouteTable
ec2:EnableTransitGatewayRouteTablePropagation  ec2:DisableTransitGatewayRouteTablePropagation
sts:GetCallerIdentity
iam:CreateServiceLinkedRole
```

---

## 3. Ubuntu jumphost setup

### 3.1 VM requirements

| Item | Value |
|---|---|
| Image | Ubuntu 22.04 or 24.04 LTS |
| Size | `t3.small` (2 vCPU / 2 GB) is enough; Terraform is I/O-light |
| Disk | 20 GB gp3 (Terraform + provider ~500 MB, logs are small) |
| Network | public subnet with a route to an IGW (or NAT) — needs outbound HTTPS to `registry.terraform.io`, `releases.hashicorp.com`, `pypi.org`, and the Ubuntu archives; needs **outbound TCP 22 to the lab's EIPs** and TCP 8443 for the FGT GUI |
| Key pair | the same key pair the lab will use; its private key must be on the VM |
| IAM instance profile | the role from §2.3 A (or use option B/C) |

### 3.2 Packages

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg unzip git jq openssh-client \
                        python3 python3-pip python3-venv python3-paramiko

# AWS CLI v2
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscliv2.zip
sudo unzip -q /tmp/awscliv2.zip -d /tmp && sudo /tmp/aws/install

# Terraform (HashiCorp apt repo)
curl -fsSL https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt-get update && sudo apt-get install -y terraform
terraform -version   # tested with v1.17.2; >= 1.0 required by versions.tf
```

If `python3-paramiko` is not in the distro you pick, use a venv instead:

```bash
python3 -m venv ~/.venvs/lab && ~/.venvs/lab/bin/pip install paramiko
# then run the helpers with ~/.venvs/lab/bin/python3
```

### 3.3 Get the code and the key

```bash
mkdir -p ~/projects && cd ~/projects
# A) with a GitHub deploy key (repo is private)
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519 -N "" -C "fgtlab-jumphost"   # add the .pub as a deploy key
git clone git@github.com:ibsina/fgt-aa-ipsec-hub.git
# B) or copy the working tree from wherever it lives
#   tar czf - --exclude=.terraform --exclude='*.tfstate*' /home/ubuntu/projects/fgt-aa-ipsec-hub \
#     | ssh ubuntu@<jumphost> 'tar xzf - -C ~/projects'
cd fgt-aa-ipsec-hub

# private key for the EC2 key pair (never in git — *.pem is gitignored)
scp /path/to/<KEY_NAME>.pem ubuntu@<jumphost>:~/projects/fgt-aa-ipsec-hub/<KEY_NAME>.pem
chmod 600 ~/projects/fgt-aa-ipsec-hub/<KEY_NAME>.pem
```

Verify credentials and the account identity **before** touching Terraform:

```bash
aws sts get-caller-identity
aws ec2 describe-key-pairs --region <REGION> --key-names <KEY_NAME> \
  --query 'KeyPairs[0].[KeyName,KeyFingerprint]'
aws ec2 describe-regions --region-names <REGION> --query 'Regions[0].OptInStatus'
aws ec2 describe-addresses --region <REGION> --query 'length(Addresses)'   # must be <= 1
```

---

## 4. Configure for the new account/region

### 4.1 `terraform.tfvars`

```hcl
access_key = ""            # empty -> default credential chain (instance role)
secret_key = ""
region     = "<REGION>"
az1        = "<REGION>a"
az2        = "<REGION>c"   # must be a real AZ, and different from az1
license_type = "payg"
size       = "t3.small"    # FortiGate instance size; do not use t3.micro (below the FGT minimum)
keyname    = "<KEY_NAME>"  # must exist in <REGION>
adminsport = "8443"
ssh_allowed_cidrs = ["<JUMPHOST_PUBLIC_IP>/32"]   # who may SSH the branch Ubuntu; no default!
```

Checklist:
* `variables.tf` → the `fgtami` map must contain `<REGION>` with `x86.payg` (FortiGate-VM
  8.0.2). If the region is not in the map, add it (the AMI ID is region-specific; find it
  in the Marketplace / `aws ec2 describe-images --owners aws-marketplace
  --filters 'Name=name,Values=FortiGate-VM*8.0.2*'`).
* `ubuntu_ami` in `variables.tf` is hardcoded for ap-northeast-2 but is unused — the Ubuntu
  VMs use the `data "aws_ami" "ubuntu"` lookup (Canonical owner), which works in any region.
* The two App VPCs assume `az1` and `az2` both host the required subnets; keep both real.
* Keep `bucket = false` (default). `true` would require BYOL `.lic` files + S3 permissions.

### 4.2 Path fixes in the helper scripts

`provision_fgt.py` and the diagnostic helpers hardcode the Hermes host's paths. On the
jumphost either keep the same layout (`/home/ubuntu/projects/fgt-aa-ipsec-hub`) or patch:

```bash
cd ~/projects/fgt-aa-ipsec-hub
sed -i "s#/home/ubuntu/projects/fgt-aa-ipsec-hub#$(pwd)#g" \
    provision_fgt.py fgt_cli.py pingtest.py fgt_ping.py sniff.py
sed -i "s#/home/ubuntu/ibnu-seoul.pem#$(pwd)/<KEY_NAME>.pem#" debugflow.py
sed -i "s#isina-key-my.pem#<KEY_NAME>.pem#g" provision_fgt.py fgt_cli.py pingtest.py fgt_ping.py sniff.py
grep -rn "\.pem" *.py    # should now show only the local key path
```

### 4.3 `.env`/FGT passwords

The lab's post-apply config is pushed with **SSH key auth as `admin`** using the EC2 key
pair, so no FortiGate password is needed. The REST-API tooling in `fortigate-api/`
(`devices.json`, api tokens) is per-deployment: it is gitignored and only relevant if you
want to use `fortigate-api/provision_fgt_api.py` instead of `provision_fgt.py`.

### 4.4 State

The stack uses a **local backend** — `terraform.tfstate` lives in the project dir on the
jumphost. Consequences:
* Do not terminate the jumphost while the lab exists, or you lose the ability to destroy
  cleanly (you would have to delete resources by hand/from the console).
* If the jumphost is ephemeral, add a remote backend first (S3 state bucket is **not**
  created by this stack — create it yourself and add a `backend "s3"` block), or snapshot
  the project dir (including `terraform.tfstate`) somewhere safe after each apply.

---

## 5. Deploy

```bash
cd ~/projects/fgt-aa-ipsec-hub

# 1. providers (once, or after changing versions.tf)
terraform init

# 2. review, then build (~10-15 min; the two TGW Connect peers are created LAST,
#    ~8-10 min in — that is not a hang)
terraform plan
terraform apply -auto-approve

# 3. push IPsec + eBGP + policies to the three FortiGates (must run AFTER apply:
#    it uses the new EIPs from the outputs; ~6 min)
python3 provision_fgt.py            # or ~/.venvs/lab/bin/python3 provision_fgt.py

# 4. re-create the App VPC Ubuntu VMs: their nginx install on first boot races the
#    TGW Connect peers (no route out yet) and often fails
terraform apply -auto-approve -replace=aws_instance.app1ubuntu -replace=aws_instance.app2ubuntu
```

`provision_fgt.py` reads `terraform output -json`, configures hub1 / hub2 / branch FGTs
(IPsec phase1+phase2, X.509 signature auth, PQC `addke1 ml-kem-1024`, DPD, eBGP with
TCP-AO, ECMP), and prints each device's tunnel + BGP summary.

Step 5, if you want the REST-API tooling: put the new EIPs into
`fortigate-api/devices.json` and mint an `api-user` on each FGT
(`fortigate-api/tools/fgt_api_user.py`); the previous deployment's tokens do not carry
over, and a fresh apply means **new EIPs every time**.

---

## 6. Verify

```bash
# public endpoints
terraform output

# tunnels + BGP per device
python3 fgt_cli.py <FGT-IP> "get vpn ipsec tunnel summary" "get router info bgp summary"

# deep checks on a hub
python3 fgt_cli.py <HUB1-IP> "diagnose vpn ike gateway list" \
                             "diagnose sys tcp-auth-options" \
                             "diagnose sys session sync"
```

Healthy state:

| Check | Expected |
|---|---|
| `terraform apply` | `98 added, 0 changed, 0 destroyed` |
| EC2 status | all 3 FGTs `ok ok` (`aws ec2 describe-instance-status`) |
| IPsec | hub1/hub2 `to-branch` `1/1`; branch `to-hub1` + `to-hub2` up |
| PQC | `PQC-KEM (IKE): yes` in `diagnose vpn ike gateway list` |
| X.509 | `peer-id-auth: yes`, peer cert subject shown |
| eBGP | hub↔branch Established (PfxRcd > 0), each hub↔TGW Established |
| TCP-AO | `diagnose sys tcp-auth-options` → `alg=2(aes128)` |
| FGSP | `diagnose sys session sync` → counters + `udp pkts send/recv` > 0 on both hubs |
| End to end | branch FGT `execute ping 192.168.50.200` and `...100.200` → **0% loss** |
| Web VIPs | `http://<HUB1-EIP>:8081` and `:8082` → 200; FGT GUI `:8443` → 200 |

Branch→App reachability from the branch Ubuntu (needs your IP in `ssh_allowed_cidrs`):

```bash
ssh -i <KEY_NAME>.pem ubuntu@$(terraform output -raw RemoteUbuntuPublicIP) \
  'ping -c 4 192.168.50.200; ping -c 4 192.168.100.200'
```

Known harmless quirk: the hub's local-out `execute ping` toward the branch Ubuntu
(172.16.0.100) reads 100% loss — there is no `to-branch -> self` policy on the hubs. The
reverse direction and the branch→App path are the real data-plane proof.

---

## 7. Teardown

```bash
cd ~/projects/fgt-aa-ipsec-hub
terraform destroy -auto-approve      # ~8-12 min, 98 resources
terraform state list                 # must print nothing
```

Then confirm the region is clean:

```bash
aws ec2 describe-instances --region <REGION> --query 'Reservations[].Instances[].State.Name'
aws ec2 describe-addresses --region <REGION>          # 0 EIPs from this stack
aws ec2 describe-transit-gateways --region <REGION> --query 'TransitGateways[].State'
aws ec2 describe-volumes --region <REGION>            # no orphans
```

Cost note: nothing is left running between sessions — the FGTs are stop/start-able but
A/A standalone hub pairs are re-applied rather than stopped, because stopping them changes
the GPU-free but still billable hours and the EIPs move on every fresh apply.

---

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `AccessDenied ... iam:CreateRole` / `iam:CreateInstanceProfile` | §2.2 policy not attached |
| `not authorized to perform: iam:PassRole` on `RunInstances` | §2.2 `PassFortiGateProfileToEC2` statement missing (or wrong `iam:PassedToService` condition) |
| `OptInRequired ... AWS Marketplace product` | account not subscribed to the FortiGate-VM PAYG listing in that region — subscribe in the console (§2.4); IAM cannot fix it |
| `AddressLimitExceeded` | 4 free EIPs needed; raise the quota or release unused EIPs (§2.5) |
| `InvalidKeyPair.NotFound` / SSH to FGT refused | key pair does not exist **in that region**, or the `.pem` on the jumphost does not match it (compare `openssl pkcs8 -topk8 -nocrypt -outform DER -in key.pem \| openssl sha1` against the key-pair fingerprint) |
| `Error: No declaration found for variable ssh_allowed_cidrs` | set it in `terraform.tfvars`; it has no default |
| TGW Connect peers take 8-10 min then finish | normal — they are created last |
| App VPC web pages 404/refused after apply | first-boot race — run the `-replace` step (§5 step 4) |
| `ModuleNotFoundError: No module named 'paramiko'` | install `python3-paramiko` or use a venv; the system python may not have it |
| FortiGate tunnels down after `apply` | re-run `provision_fgt.py` — every apply allocates new EIPs, and the IPsec peer addresses were baked from the old ones |
| Duplicate-name errors on re-apply in the same VPC | security-group names ("Public Allow", …) are hardcoded per VPC; use a fresh VPC CIDR or destroy first |
| `Remote end closed connection` while pushing REST config | FortiOS reloads mgmt daemons on cert/CA changes; the `fortigate-api` client already retries — just re-run |

---

## 9. Reference: files that matter for the deploy

| File | Purpose |
|---|---|
| `versions.tf`, `provider.tf` | Terraform >= 1.0; AWS provider ~> 6.0, cloudinit, random; region + optional static keys |
| `terraform.tfvars` | region, AZs, size, key name, admin port, `ssh_allowed_cidrs` — **edit per account** |
| `variables.tf` | CIDs, FGT IPs, the per-region FortiGate AMI map, sizes |
| `vpc.tf`, `network.tf` | VPCs/subnets/routes/SGs/EIPs |
| `transitgwy.tf` | TGW, VPC attachments, Connect attachment + 2 peers, RT assoc/prop |
| `fgt-hub1.tf`, `fgt-hub2.tf`, `fgt-remote.tf` | FGT instances + ENIs (+ instance-profile reference) |
| `ubuntu.tf` | 3 Ubuntu VMs + SGs + branch EIP |
| `iamrole.tf` | the role/profile/policy the stack creates (see §2) |
| `fgtvm.conf`, `fgtvm2.conf`, `fgt-remote.conf` | cloud-init bootstrap (ports, GRE, BGP to TGW) |
| `provision_fgt.py`, `fgt_cli.py`, `pingtest.py`, `fgt_ping.py`, `sniff.py`, `debugflow.py` | post-apply push + diagnostics (patch the hardcoded paths, §4.2) |
| `app-web.sh` | nginx landing page user_data for the App VPC Ubuntus |
| `RESUME.md`, `README.md` | the lab's full engineering history and verification results |
