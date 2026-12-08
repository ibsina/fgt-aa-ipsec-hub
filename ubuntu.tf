// ==========================================================================
// Ubuntu test VMs
//   - app1   : App VPC1, public subnet 192.168.50.0/25  (private IP 192.168.50.100)
//   - app2   : App VPC2, public subnet 192.168.100.0/25 (private IP 192.168.100.100)
//   - remote : remote-VPC private subnet (behind the branch FGT), 172.16.0.100
// ==========================================================================

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }
  filter {
    name   = "state"
    values = ["available"]
  }
}

// SG for App VPC2 Ubuntu (SG in App VPC1 is defined in network.tf as ubuntu_sg)
resource "aws_security_group" "ubuntu2_sg" {
  name        = "Ubuntu Test SG 2"
  description = "Ubuntu test VM (App VPC2) - SSH + ICMP"
  vpc_id      = aws_vpc.customer2-vpc.id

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

  # nginx on the App VPC2 Ubuntu (reached through the hub HTTP VIP port-forward)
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
    Name = "Ubuntu Test SG 2"
  }
}

// SG for the remote-branch Ubuntu (behind the branch FGT)
resource "aws_security_group" "remote_ubuntu_sg" {
  name        = "Remote Ubuntu SG"
  description = "Remote branch Ubuntu - SSH (restricted) + ICMP"
  vpc_id      = aws_vpc.remote-vpc.id

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "6"
    cidr_blocks = var.ssh_allowed_cidrs
  }

  ingress {
    from_port   = -1
    to_port     = -1
    protocol    = "1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "Remote Ubuntu SG"
  }
}

// --------------------------------------------------------------------------
// App VPC1 Ubuntu
// --------------------------------------------------------------------------
resource "aws_instance" "app1ubuntu" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.ubuntu_size
  availability_zone      = var.az1
  key_name               = var.keyname
  subnet_id              = aws_subnet.csprivatesubnetaz1.id
  private_ip             = var.appubuntupriip[0]
  vpc_security_group_ids = [aws_security_group.ubuntu_sg.id]
  user_data              = file("${path.module}/app-web.sh")

  root_block_device {
    volume_type = "gp2"
    volume_size = "8"
  }

  tags = {
    Name = "Ubuntu-AppVPC1"
  }
}

// --------------------------------------------------------------------------
// App VPC2 Ubuntu
// --------------------------------------------------------------------------
resource "aws_instance" "app2ubuntu" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.ubuntu_size
  availability_zone      = var.az2
  key_name               = var.keyname
  subnet_id              = aws_subnet.cs2privatesubnetaz2.id
  private_ip             = var.app2ubuntupriip[0]
  vpc_security_group_ids = [aws_security_group.ubuntu2_sg.id]
  user_data              = file("${path.module}/app-web.sh")

  root_block_device {
    volume_type = "gp2"
    volume_size = "8"
  }

  tags = {
    Name = "Ubuntu-AppVPC2"
  }
}

// --------------------------------------------------------------------------
// Remote-branch Ubuntu (behind the branch FGT; no public IP)
// --------------------------------------------------------------------------
resource "aws_instance" "remoteubuntu" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.ubuntu_size
  availability_zone      = var.az1
  key_name               = var.keyname
  subnet_id              = aws_subnet.remoteprivatesubnetaz1.id
  private_ip             = var.remoteubuntupriip
  vpc_security_group_ids = [aws_security_group.remote_ubuntu_sg.id]

  root_block_device {
    volume_type = "gp2"
    volume_size = "8"
  }

  tags = {
    Name = "Ubuntu-RemoteBranch"
  }
}

// Elastic IP so the remote-branch Ubuntu has its own public address and can be
// SSH'd into directly (its subnet default route now points at the IGW), instead
// of only through the branch FGT VIP port-forward.
resource "aws_eip" "RemoteUbuntuEIP" {
  depends_on = [aws_internet_gateway.remoteigw]
  domain     = "vpc"
  instance   = aws_instance.remoteubuntu.id
  tags = {
    Name = "remote-ubuntu-eip"
  }
}
