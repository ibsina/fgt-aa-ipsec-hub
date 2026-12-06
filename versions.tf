terraform {
  required_version = ">= 1.0"
  required_providers {
    # primary_network_interface on aws_instance requires hashicorp/aws >= 6.10.
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    cloudinit = {
      source  = "hashicorp/cloudinit"
      version = "~> 2.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}
