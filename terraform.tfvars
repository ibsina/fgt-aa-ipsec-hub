// AWS Configuration - credentials come from the EC2 instance role,
// so access_key/secret_key are left empty (provider falls back to the chain).
access_key = ""
secret_key = ""

// Malaysia region (AWS Asia Pacific - Malaysia)
region = "ap-southeast-5"
az1    = "ap-southeast-5a"
az2    = "ap-southeast-5c"

// PAYG (on-demand AWS Marketplace) licensing
license_type = "payg"

// Instance size (x86_64) for the FortiGates
size = "t3.small"

// Existing EC2 key pair used for SSH to the FortiGates / Ubuntu VMs.
// Private key copied into this project dir as isina-key-my.pem.
keyname = "isina-key-my"

// Admin HTTPS port
adminsport = "8443"

// Source CIDR(s) allowed to SSH directly into the remote-branch Ubuntu VM.
// Restrict this to your own admin IP/CIDR.
ssh_allowed_cidrs = ["176.23.0.0/16"]

