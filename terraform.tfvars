// AWS Configuration - credentials come from the EC2 instance role,
// so access_key/secret_key are left empty (provider falls back to the chain).
access_key = ""
secret_key = ""

// Seoul region
region = "ap-northeast-2"
az1    = "ap-northeast-2a"
az2    = "ap-northeast-2c"

// PAYG (on-demand AWS Marketplace) licensing
license_type = "payg"

// Instance size (x86_64) for the FortiGates
size = "c5.xlarge"

// Existing EC2 key pair used for SSH to the FortiGates / Ubuntu VMs
keyname = "ibnu-seoul"

// Admin HTTPS port
adminsport = "8443"

// Source CIDR(s) allowed to SSH directly into the remote-branch Ubuntu VM.
// Restrict this to your own admin IP/CIDR.
ssh_allowed_cidrs = ["176.23.0.0/16"]

