// ==========================================================================
// Remote-branch FortiGate  (single FGT in remote-VPC, the "Singtel" branch)
// Terminates the site-to-site IPsec tunnels to the A/A hub over port1.
// ==========================================================================
resource "aws_network_interface" "rem-eth0" {
  description = "fgtrem-port1"
  private_ips = var.remotefgtport1ip
  subnet_id   = aws_subnet.remotepublicsubnetaz1.id
}
resource "aws_network_interface" "rem-eth1" {
  description       = "fgtrem-port2"
  subnet_id         = aws_subnet.remoteprivatesubnetaz1.id
  private_ips       = var.remotefgtport2ip
  source_dest_check = false
}

resource "aws_network_interface_sg_attachment" "rem-publicattachment" {
  depends_on           = [aws_network_interface.rem-eth0]
  security_group_id    = aws_security_group.remote_public_allow.id
  network_interface_id = aws_network_interface.rem-eth0.id
}

resource "aws_network_interface_sg_attachment" "rem-internalattachment" {
  depends_on           = [aws_network_interface.rem-eth1]
  security_group_id    = aws_security_group.remote_allow_all.id
  network_interface_id = aws_network_interface.rem-eth1.id
}

data "cloudinit_config" "remconfig" {
  gzip          = false
  base64_encode = false

  part {
    filename     = "config"
    content_type = "text/x-shellscript"
    content = templatefile("${var.bootstrap-fgtrem}", {
      adminsport = "${var.adminsport}"
      port1_ip   = "${var.remotefgtport1ip[0]}"
      port1_mask = "${cidrnetmask(var.remotepubliccidraz1)}"
      port2_ip   = "${var.remotefgtport2ip[0]}"
      port2_mask = "${cidrnetmask(var.remoteprivatecidraz1)}"
      defaultgwy = cidrhost(var.remotepubliccidraz1, 1)
    })
  }

  part {
    filename     = "license"
    content_type = "text/plain"
    content      = var.license_type == "byol" ? (var.license_format == "token" ? "LICENSE-TOKEN:${chomp(file("${var.licenses[0]}"))} INTERVAL:4 COUNT:4" : "${file("${var.licenses[0]}")}") : ""
  }
}

resource "aws_instance" "fgtrem" {
  ami               = var.fgtami[var.region][var.arch][var.license_type]
  instance_type     = var.size
  availability_zone = var.az1
  key_name          = var.keyname

  user_data = "${data.cloudinit_config.remconfig.rendered}"

  iam_instance_profile = var.bucket ? aws_iam_instance_profile.fortigate[0].id : aws_iam_instance_profile.fortigateha.id

  root_block_device {
    volume_type = "gp2"
    volume_size = "2"
  }

  ebs_block_device {
    device_name = "/dev/sdb"
    volume_size = "30"
    volume_type = "gp2"
  }

  primary_network_interface {
    network_interface_id = aws_network_interface.rem-eth0.id
  }

  tags = {
    Name = "FortiGate-Remote-Singtel"
  }
}

resource "aws_network_interface_attachment" "rem-eth1-attach" {
  instance_id          = aws_instance.fgtrem.id
  network_interface_id = aws_network_interface.rem-eth1.id
  device_index         = 1
}
