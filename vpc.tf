// ==========================================================================
// Hub FortiGate security VPC  (A/A cluster of two standalone FortiGates)
// ==========================================================================
resource "aws_vpc" "fgtvm-vpc" {
  cidr_block           = var.vpccidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  instance_tenancy     = "default"
  tags = {
    Name = "fgt-aa-hub-vpc"
  }
}

resource "aws_subnet" "publicsubnetaz1" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.publiccidraz1
  availability_zone = var.az1
  tags = {
    Name = "fgt public subnet az1"
  }
}

resource "aws_subnet" "privatesubnetaz1" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.privatecidraz1
  availability_zone = var.az1
  tags = {
    Name = "fgt private subnet az1"
  }
}

resource "aws_subnet" "hasyncsubnetaz1" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.hasynccidraz1
  availability_zone = var.az1
  tags = {
    Name = "fgt mgmt subnet az1"
  }
}

resource "aws_subnet" "transitsubnetaz1" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.attachcidraz1
  availability_zone = var.az1
  tags = {
    Name = "fgt transit attach subnet az1"
  }
}

resource "aws_subnet" "publicsubnetaz2" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.publiccidraz2
  availability_zone = var.az2
  tags = {
    Name = "fgt public subnet az2"
  }
}

resource "aws_subnet" "privatesubnetaz2" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.privatecidraz2
  availability_zone = var.az2
  tags = {
    Name = "fgt private subnet az2"
  }
}

resource "aws_subnet" "hasyncsubnetaz2" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.hasynccidraz2
  availability_zone = var.az2
  tags = {
    Name = "fgt mgmt subnet az2"
  }
}

resource "aws_subnet" "transitsubnetaz2" {
  vpc_id            = aws_vpc.fgtvm-vpc.id
  cidr_block        = var.attachcidraz2
  availability_zone = var.az2
  tags = {
    Name = "fgt transit attach subnet az2"
  }
}

// ==========================================================================
// App VPC1  (customer-vpc)
// ==========================================================================
resource "aws_vpc" "customer-vpc" {
  cidr_block           = var.csvpccidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  instance_tenancy     = "default"
  tags = {
    Name = "app-vpc1"
  }
}

// private subnet: attached to the Transit Gateway (traffic hairpins via the FGTs);
// also hosts the Ubuntu test VM (behind the FGTs)
resource "aws_subnet" "csprivatesubnetaz1" {
  vpc_id            = aws_vpc.customer-vpc.id
  cidr_block        = var.csprivatecidraz1
  availability_zone = var.az1
  tags = {
    Name = "app1 private subnet az1"
  }
}

// ==========================================================================
// App VPC2  (customer2-vpc)
// ==========================================================================
resource "aws_vpc" "customer2-vpc" {
  cidr_block           = var.cs2vpccidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  instance_tenancy     = "default"
  tags = {
    Name = "app-vpc2"
  }
}

resource "aws_subnet" "cs2privatesubnetaz2" {
  vpc_id            = aws_vpc.customer2-vpc.id
  cidr_block        = var.cs2privatecidraz2
  availability_zone = var.az2
  tags = {
    Name = "app2 private subnet az2"
  }
}

// ==========================================================================
// Remote branch VPC  (remote-VPC, 172.16.0.0/24) - simulates a remote /
// Singtel branch.  Single FortiGate terminates the site-to-site IPsec tunnels
// to the A/A hub; a single Ubuntu VM sits behind it.
// ==========================================================================
resource "aws_vpc" "remote-vpc" {
  cidr_block           = var.remotevpccidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  instance_tenancy     = "default"
  tags = {
    Name = "remote-vpc"
  }
}

resource "aws_subnet" "remotepublicsubnetaz1" {
  vpc_id                  = aws_vpc.remote-vpc.id
  cidr_block              = var.remotepubliccidraz1
  availability_zone       = var.az1
  map_public_ip_on_launch = false
  tags = {
    Name = "remote public subnet az1"
  }
}

resource "aws_subnet" "remoteprivatesubnetaz1" {
  vpc_id            = aws_vpc.remote-vpc.id
  cidr_block        = var.remoteprivatecidraz1
  availability_zone = var.az1
  tags = {
    Name = "remote private subnet az1"
  }
}

# S3 endpoint inside the hub VPC (only when bootstrap bucket is enabled)
resource "aws_vpc_endpoint" "s3-endpoint-fgtvm-vpc" {
  count           = var.bucket ? 1 : 0
  vpc_id          = aws_vpc.fgtvm-vpc.id
  service_name    = "com.amazonaws.${var.region}.s3"
  route_table_ids = [aws_route_table.fgtvmpublicrt.id]
  policy          = <<POLICY
{
    "Statement": [
        {
            "Action": "*",
            "Effect": "Allow",
            "Resource": "*",
            "Principal": "*"
        }
    ]
}
POLICY
  tags = {
    Name = "fgtvm-endpoint-to-s3"
  }
}
