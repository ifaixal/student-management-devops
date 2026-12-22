#!/usr/bin/env bash
# Run on the Jenkins VM as root, from this directory: ./start.sh <public host name>
set -euo pipefail
host="${1:?public host name}"
docker network create ci 2>/dev/null || true
docker build -t project-jenkins .
docker rm -f jenkins caddy 2>/dev/null || true

# The Docker socket lets pipeline stages build images on this VM. It also gives
# Jenkins root-level control of the VM, so this VM must run nothing else.
docker run -d --name jenkins --restart unless-stopped --network ci \
  -v jenkins_home:/var/jenkins_home -v /var/run/docker.sock:/var/run/docker.sock \
  --group-add "$(stat -c %g /var/run/docker.sock)" project-jenkins

# Caddy adds HTTPS, so passwords and tokens never cross the network in clear text.
docker run -d --name caddy --restart unless-stopped --network ci -p 80:80 -p 443:443 \
  -v caddy_data:/data caddy:2 caddy reverse-proxy --from "$host" --to jenkins:8080
