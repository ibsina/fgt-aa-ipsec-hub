// ==========================================================================
// Internet Gateways
// ==========================================================================
resource "aws_internet_gateway" "fgtvmigw" {
  vpc_id = aws_vpc.fgtvm-vpc.id
  tags = {
    Name = "fgt-aa-hub-igw"
  }
}

resource "aws_internet_gateway" "remoteigw" {
  vpc_id = aws_vpc.remote-vpc.id
  tags = {
    Name = "remote-igw"
  }
}

// ==========================================================================
// Hub FGT VPC route tables
// ==========================================================================
resource "aws_route_table" "fgtvmpublicrt" {
  vpc_id = aws_vpc.fgtvm-vpc.id
  tags = {
    Name = "fgtvm-public-rt"
  }
}

resource "aws_route_table" "fgtvmprivatert" {
  vpc_id = aws_vpc.fgtvm-vpc.id
  tags = {
    Name = "fgtvm-private-rt"
  }
}

resource "aws_route_table" "fgtvmtgwrt" {
  vpc_id = aws_vpc.fgtvm-vpc.id
  tags = {
    Name = "fgtvm-tgw-rt"
  }
}

resource "aws_route" "externalroute" {
  route_table_id         = aws_route_table.fgtvmpublicrt.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.fgtvmigw.id
}

resource "aws_route" "internalroutegre" {
  depends_on             = [aws_instance.fgtvm]
  route_table_id         = aws_route_table.fgtvmprivatert.id
  destination_cidr_block = "1.0.0.0/8"
  transit_gateway_id     = aws_ec2_transit_gateway.terraform-tgwy.id
}

resource "aws_route_table_association" "fgttgwyassociateaz1" {
  subnet_id      = aws_subnet.transitsubnetaz1.id
  route_table_id = aws_route_table.fgtvmtgwrt.id
}

resource "aws_route_table_association" "fgtpublicassociateaz1" {
  subnet_id      = aws_subnet.publicsubnetaz1.id
  route_table_id = aws_route_table.fgtvmpublicrt.id
}

resource "aws_route_table_association" "fgtpublicassociateaz2" {
  subnet_id      = aws_subnet.publicsubnetaz2.id
  route_table_id = aws_route_table.fgtvmpublicrt.id
}

resource "aws_route_table_association" "fgthasyncassociateaz1" {
  subnet_id      = aws_subnet.hasyncsubnetaz1.id
  route_table_id = aws_route_table.fgtvmpublicrt.id
}

resource "aws_route_table_association" "fgthasyncassociateaz2" {
  subnet_id      = aws_subnet.hasyncsubnetaz2.id
  route_table_id = aws_route_table.fgtvmpublicrt.id
}

resource "aws_route_table_association" "fgtprivateassociateaz1" {
  subnet_id      = aws_subnet.privatesubnetaz1.id
  route_table_id = aws_route_table.fgtvmprivatert.id
}

resource "aws_route_table_association" "fgtprivateassociateaz2" {
  subnet_id      = aws_subnet.privatesubnetaz2.id
  route_table_id = aws_route_table.fgtvmprivatert.id
}

// ==========================================================================
// App VPC1 route tables
//   - private subnet -> TGW (behind the FGTs, template default)
//   - public subnet  -> IGW, with explicit remote/sibling routes via TGW
// ==========================================================================
resource "aws_route_table" "csprivatert2" {
  vpc_id = aws_vpc.customer-vpc.id
  tags = {
    Name = "app1-private-rt"
  }
}

resource "aws_route" "csexternalroute" {
  depends_on             = [aws_route_table.csprivatert2]
  route_table_id         = aws_route_table.csprivatert2.id
  destination_cidr_block = "0.0.0.0/0"
  transit_gateway_id     = aws_ec2_transit_gateway.terraform-tgwy.id
}

resource "aws_route_table_association" "csexternalassociateaz1" {
  subnet_id      = aws_subnet.csprivatesubnetaz1.id
  route_table_id = aws_route_table.csprivatert2.id
}

// ==========================================================================
// App VPC2 route tables
// ==========================================================================
resource "aws_route_table" "cs2privatert2" {
  vpc_id = aws_vpc.customer2-vpc.id
  tags = {
    Name = "app2-private-rt"
  }
}

resource "aws_route" "cs2externalroute" {
  depends_on             = [aws_route_table.cs2privatert2]
  route_table_id         = aws_route_table.cs2privatert2.id
  destination_cidr_block = "0.0.0.0/0"
  transit_gateway_id     = aws_ec2_transit_gateway.terraform-tgwy.id
}

resource "aws_route_table_association" "cs2externalassociateaz2" {
  subnet_id      = aws_subnet.cs2privatesubnetaz2.id
  route_table_id = aws_route_table.cs2privatert2.id
}

// ==========================================================================
// Remote VPC route tables
//   - public subnet  -> IGW
//   - private subnet -> remote FGT port2 ENI  (Ubuntu is "behind" the FGT)
// ==========================================================================
resource "aws_route_table" "remotepublicrt" {
  vpc_id = aws_vpc.remote-vpc.id
  tags = {
    Name = "remote-public-rt"
  }
}

resource "aws_route_table" "remoteprivatert" {
  vpc_id = aws_vpc.remote-vpc.id
  tags = {
    Name = "remote-private-rt"
  }
}

resource "aws_route" "remotepublicexternal" {
  route_table_id         = aws_route_table.remotepublicrt.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.remoteigw.id
}

// default route of the branch private subnet -> IGW, so the behind-FGT Ubuntu
// has direct internet access and can be reached directly on its own EIP.
// App-VPC reachability is preserved by the more-specific routes below.
resource "aws_route" "remoteprivatedefault" {
  route_table_id         = aws_route_table.remoteprivatert.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.remoteigw.id
}

// Keep the branch-private subnet able to reach the App VPCs through the branch
// FGT (port2) -> IPsec -> hub -> TGW, even though the default route is now IGW.
resource "aws_route" "remoteprivate_app1" {
  depends_on             = [aws_instance.fgtrem]
  route_table_id         = aws_route_table.remoteprivatert.id
  destination_cidr_block = var.csvpccidr
  network_interface_id   = aws_network_interface.rem-eth1.id
}

resource "aws_route" "remoteprivate_app2" {
  depends_on             = [aws_instance.fgtrem]
  route_table_id         = aws_route_table.remoteprivatert.id
  destination_cidr_block = var.cs2vpccidr
  network_interface_id   = aws_network_interface.rem-eth1.id
}

resource "aws_route_table_association" "remotepublicassociateaz1" {
  subnet_id      = aws_subnet.remotepublicsubnetaz1.id
  route_table_id = aws_route_table.remotepublicrt.id
}

resource "aws_route_table_association" "remoteprivateassociateaz1" {
  subnet_id      = aws_subnet.remoteprivatesubnetaz1.id
  route_table_id = aws_route_table.remoteprivatert.id
}

// ==========================================================================
// Elastic IPs  (one per FortiGate port1 - the public IP addresses that
// terminate the site-to-site IPsec tunnels and provide management access)
// ==========================================================================
resource "aws_eip" "FGTPublicIP" {
  depends_on        = [aws_instance.fgtvm]
  domain            = "vpc"
  network_interface = aws_network_interface.eth0.id
}

resource "aws_eip" "FGTPublicIP2" {
  depends_on        = [aws_instance.fgtvm2]
  domain            = "vpc"
  network_interface = aws_network_interface.eth0-2.id
}

resource "aws_eip" "RemoteFGTIP" {
  depends_on        = [aws_instance.fgtrem]
  domain            = "vpc"
  network_interface = aws_network_interface.rem-eth0.id
}

// ==========================================================================
// Security groups
// ==========================================================================
resource "aws_security_group" "public_allow" {
  name        = "Public Allow"
  description = "Public Allow traffic (incl. IPsec)"
  vpc_id      = aws_vpc.fgtvm-vpc.id

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 8443
    to_port     = 8443
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # IKE / NAT-T for the site-to-site IPsec tunnels
  ingress {
    from_port   = 500
    to_port     = 500
    protocol    = "17"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 4500
    to_port     = 4500
    protocol    = "17"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # ICMP (troubleshooting)
  ingress {
    from_port   = -1
    to_port     = -1
    protocol    = "1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # VIP port-forwards to the behind-FGT Ubuntu test VMs
  ingress {
    from_port   = 2222
    to_port     = 2222
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 2223
    to_port     = 2223
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # HTTP VIPs to the App VPC Ubuntus' nginx (8081 -> App VPC1, 8082 -> App VPC2)
  ingress {
    from_port   = 8081
    to_port     = 8082
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "Public Allow"
  }
}

resource "aws_security_group" "allow_all" {
  name        = "Allow All"
  description = "Allow all traffic"
  vpc_id      = aws_vpc.fgtvm-vpc.id

  ingress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "Public Allow All"
  }
}

// Remote-branch FGT security group (IPsec on port1)
resource "aws_security_group" "remote_public_allow" {
  name        = "Remote Public Allow"
  description = "Remote branch FGT - IPsec + management"
  vpc_id      = aws_vpc.remote-vpc.id

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 8443
    to_port     = 8443
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 500
    to_port     = 500
    protocol    = "17"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 4500
    to_port     = 4500
    protocol    = "17"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = -1
    to_port     = -1
    protocol    = "1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 2222
    to_port     = 2222
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "Remote Public Allow"
  }
}

resource "aws_security_group" "remote_allow_all" {
  name        = "Remote Allow All"
  description = "Remote branch FGT internal interfaces"
  vpc_id      = aws_vpc.remote-vpc.id

  ingress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "Remote Allow All"
  }
}

// Ubuntu test-VM security group (App VPCs): SSH + ICMP from anywhere,
// all egress (so the ping tests and SSH management both work).
resource "aws_security_group" "ubuntu_sg" {
  name        = "Ubuntu Test SG"
  description = "Ubuntu test VMs - SSH + ICMP"
  vpc_id      = aws_vpc.customer-vpc.id

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = -1
    to_port     = -1
    protocol    = "1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # nginx on the App VPC Ubuntu (reached through the hub HTTP VIP port-forward)
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "6"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "Ubuntu Test SG"
  }
}
