output "FGTPublicIP" {
  description = "Hub FGT #1 public IP (port1, IPsec + management)"
  value       = aws_eip.FGTPublicIP.public_ip
}

output "FGTPublicIP2" {
  description = "Hub FGT #2 public IP (port1, IPsec + management)"
  value       = aws_eip.FGTPublicIP2.public_ip
}

output "RemoteFGTIP" {
  description = "Remote branch FGT public IP (port1, IPsec initiator)"
  value       = aws_eip.RemoteFGTIP.public_ip
}

output "AppVPC1UbuntuPublicIP" {
  value = aws_instance.app1ubuntu.public_ip
}

output "AppVPC1UbuntuPrivateIP" {
  value = aws_instance.app1ubuntu.private_ip
}

output "AppVPC2UbuntuPublicIP" {
  value = aws_instance.app2ubuntu.public_ip
}

output "AppVPC2UbuntuPrivateIP" {
  value = aws_instance.app2ubuntu.private_ip
}

output "RemoteUbuntuPrivateIP" {
  value = aws_instance.remoteubuntu.private_ip
}

output "RemoteUbuntuPublicIP" {
  description = "Remote-branch Ubuntu EIP (direct SSH; SSH restricted to ssh_allowed_cidrs)"
  value       = aws_eip.RemoteUbuntuEIP.public_ip
}

output "Username" {
  value = "admin"
}

output "HubFGT1InstanceId" {
  value = aws_instance.fgtvm.id
}

output "HubFGT2InstanceId" {
  value = aws_instance.fgtvm2.id
}

output "RemoteFGTInstanceId" {
  value = aws_instance.fgtrem.id
}

output "AppVPC1" {
  value = aws_vpc.customer-vpc.id
}

output "AppVPC2" {
  value = aws_vpc.customer2-vpc.id
}

output "RemoteVPC" {
  value = aws_vpc.remote-vpc.id
}

output "HubFGTVPC" {
  value = aws_vpc.fgtvm-vpc.id
}

output "TransitGwy" {
  value = aws_ec2_transit_gateway.terraform-tgwy.id
}
