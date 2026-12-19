# Hybrid Cloud Deployment Portal

A small hybrid cloud project. One Jenkins pipeline deploys the same Python app to a **private cloud** (Kubernetes on your own VM) or a **public cloud** (AWS EC2 or AWS Lambda). A web portal lets you pick the target, start the deployment, watch and download logs, edit firewall rules, and see which hypervisor each part runs on.

GitHub Actions and direct-deploy platforms (Firebase, Vercel) are not used.

## What it does

| Target | Where the app runs | How it is deployed |
| --- | --- | --- |
| Private | Kubernetes (k3s) on your VM | Jenkins builds a Docker image and applies `k8s.yaml` |
| Public EC2 | Docker on an AWS EC2 server | Jenkins connects over SSH and runs the image |
| Public Lambda | AWS Lambda function | Jenkins uploads `app.py` with `lambda_deploy.py` (boto3) |

Portal features: deploy form, live Jenkins log, build history with log download (success and failed), editable firewall rules for the VM (ufw) and the AWS security group, hypervisor display with `vagrant up` commands.

## Tech stack

Python, Docker, Kubernetes (k3s), Jenkins, Git/GitHub, Docker Hub, VirtualBox (or VMware, Hyper-V, KVM), Vagrant, Ubuntu Server 24.04, AWS (EC2, Lambda, IAM, security groups), ufw, Bash.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Sample app (serves a message; also the Lambda handler) |
| `Dockerfile` | Packs the app into an image |
| `k8s.yaml` | Kubernetes deployment and service (port 30080) |
| `Jenkinsfile` | The pipeline (test, build, push, deploy) |
| `lambda_deploy.py` | Updates the Lambda function |
| `portal.py` | The web portal (port 9000) |
| `Vagrantfile`, `bootstrap.sh` | Builds the private cloud VM on your hypervisor |

## Before you start

- A PC with 8 GB RAM or more and virtualization enabled in BIOS
- A hypervisor (VirtualBox is used here) and, optionally, [Vagrant](https://developer.hashicorp.com/vagrant/downloads)
- A [GitHub](https://github.com) account (fork or clone this repo)
- A [Docker Hub](https://hub.docker.com) account and an access token (Account settings, Personal access tokens, Read & Write)
- An [AWS](https://aws.amazon.com/free) account

## Step 1: Build the private cloud VM

Option A, with Vagrant (pick your hypervisor: `virtualbox`, `vmware_desktop`, `hyperv` or `libvirt`):

```bash
git clone https://github.com/omkargitcs/hybridapp.git
cd hybridapp
vagrant up --provider=virtualbox
```

Option B, manually: create an Ubuntu Server 24.04 VM (2 CPUs, 4 GB RAM, 40 GB disk, bridged network, OpenSSH installed), log in, then:

```bash
git clone https://github.com/omkargitcs/hybridapp.git
cd hybridapp
sudo bash bootstrap.sh
```

This installs Docker, Java, Jenkins and k3s. Find the VM address with `ip a` (looks like `192.168.x.x`) and connect with `ssh youruser@<vm-ip>`.

## Step 2: Set up Jenkins

1. Open `http://<vm-ip>:8080`.
2. Unlock with `sudo cat /var/lib/jenkins/secrets/initialAdminPassword`, choose **Install suggested plugins**, and create an admin user.
3. Install the **SSH Agent** plugin (Manage Jenkins, Plugins).
4. Add credentials (Manage Jenkins, Credentials, Global):

| ID | Kind | Value |
| --- | --- | --- |
| `dockerhub` | Username with password | Docker Hub username and access token |
| `ec2-key` | SSH Username with private key | Username `ubuntu`, your EC2 key pair |
| `aws-id` | Secret text | AWS access key ID (Lambda user) |
| `aws-secret` | Secret text | AWS secret access key (Lambda user) |

5. In `Jenkinsfile`, change `omkardocker063` to your Docker Hub username.
6. Create a **Pipeline** job named `hybrid-deploy`: Pipeline script from SCM, Git, your repo URL, branch `*/main`. Click **Build Now** once so the parameters appear.

## Step 3: Set up AWS (region `ap-south-1`, Mumbai)

1. **EC2:** launch an Ubuntu 24.04 `t3.micro`, create a key pair, and allow inbound SSH (port 22) from your public IP `/32` and HTTP (port 80). On the server run:
   ```bash
   sudo apt update && sudo apt install -y docker.io
   sudo usermod -aG docker ubuntu
   ```
   Copy the key to the VM: `scp key.pem youruser@<vm-ip>:~/omkar-key.pem` then `chmod 400 ~/omkar-key.pem`.
2. **Lambda:** create a function named `hybridapp` (Python 3.12), handler `app.handler`, and add a Function URL with auth type NONE.
3. **IAM users** (no console access, one access key each):
   - Jenkins user: allow `lambda:UpdateFunctionCode` and `lambda:GetFunction` on the `hybridapp` function.
   - Portal user: allow `ec2:DescribeSecurityGroups`, and `ec2:AuthorizeSecurityGroupIngress` and `ec2:RevokeSecurityGroupIngress` on your security group only.
4. In `portal.py`, set `SG_ID` to your security group ID.

Never commit keys, tokens or `.pem` files to GitHub.

## Step 4: Set up the VM firewall

```bash
sudo apt install -y ufw
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow from 192.168.31.0/24 to any port 22 proto tcp comment 'SSH'
sudo ufw allow from 192.168.31.0/24 to any port 8080 proto tcp comment 'Jenkins'
sudo ufw allow from 192.168.31.0/24 to any port 9000 proto tcp comment 'Portal'
sudo ufw allow from 192.168.31.0/24 to any port 30080 proto tcp comment 'App'
sudo ufw allow from 10.42.0.0/16 to any comment 'Kubernetes pods'
sudo ufw allow from 10.43.0.0/16 to any comment 'Kubernetes services'
sudo ufw --force enable
```

Replace `192.168.31.0/24` with your own network. Let the portal run ufw:

```bash
echo 'youruser ALL=(root) NOPASSWD: /usr/sbin/ufw' | sudo tee /etc/sudoers.d/portal-ufw
sudo chmod 440 /etc/sudoers.d/portal-ufw
```

## Step 5: Start the portal

In Jenkins, create an API token (your name, Security, Add new token), then on the VM:

```bash
cd ~/hybridapp
export JENKINS_USER=<jenkins username>
export JENKINS_TOKEN=<jenkins api token>
export AWS_ACCESS_KEY_ID=<portal user key id>
export AWS_SECRET_ACCESS_KEY=<portal user secret>
python3 portal.py
```

Open `http://<vm-ip>:9000`. To keep it running after a restart, run it as a systemd service with these variables in a root-only environment file.

## Step 6: Use it

1. Open the portal at `http://<vm-ip>:9000`.
2. Choose **Private** or **Public** (EC2 or Lambda). For EC2, enter the server's public IP.
3. Click **Deploy** and watch the live log. Download any build's log from **Build history**.
4. Open the result:

| Target | URL |
| --- | --- |
| Private | `http://<vm-ip>:30080` |
| EC2 | `http://<ec2-public-ip>` |
| Lambda | your Lambda Function URL |

5. To see a change deploy, edit the message in `app.py`, push to GitHub, and deploy again.
6. Add or delete rules in the firewall sections. The AWS section changes the real security group.

## Notes and cleanup

- If your home IP changes, SSH to EC2 stops working. Add a new `/32` rule in the portal's AWS section.
- A stopped and restarted EC2 server gets a new public IP.
- When finished, stop or terminate the EC2 instance and delete unused IAM access keys to avoid charges.

## Author

Omkar Bhalsing (GitHub: omkargitcs)
