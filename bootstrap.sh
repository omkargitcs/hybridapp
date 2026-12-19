#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y git curl wget zip unzip docker.io fontconfig openjdk-21-jre python3-boto3 ufw

if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

wget -O /etc/apt/keyrings/jenkins-keyring.asc https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" > /etc/apt/sources.list.d/jenkins.list
apt-get update
apt-get install -y jenkins
usermod -aG docker jenkins

mkdir -p /etc/rancher/k3s
printf 'disable:\n  - traefik\n  - metrics-server\n  - servicelb\n' > /etc/rancher/k3s/config.yaml
curl -sfL https://get.k3s.io | sh -
until [ -f /etc/rancher/k3s/k3s.yaml ]; do sleep 2; done

mkdir -p /var/lib/jenkins/.kube
cp /etc/rancher/k3s/k3s.yaml /var/lib/jenkins/.kube/config
chown -R jenkins:jenkins /var/lib/jenkins/.kube
echo 'jenkins ALL=(ALL) NOPASSWD: /usr/local/bin/k3s' > /etc/sudoers.d/jenkins-k3s
chmod 440 /etc/sudoers.d/jenkins-k3s

systemctl restart jenkins
echo "Done. Jenkins is on port 8080."
echo "Unlock password: $(cat /var/lib/jenkins/secrets/initialAdminPassword 2>/dev/null || echo 'not ready yet, wait a minute')"
