#!/usr/bin/env bash
# Create the whole Azure environment. Run in Azure Cloud Shell after pushing the repo.
# Usage: create-azure.sh <github-owner/repo> <unique-suffix>
set -euo pipefail
repo="${1:?owner/repo}"; suffix="${2:?unique suffix}"
rg=RG-SMS-DevOps; loc=eastasia; app="sms-$suffix"; dns="sms-jenkins-$suffix"
host="$dns.$loc.cloudapp.azure.com"

step() { printf '\n== %s\n' "$*"; }

step "Resource group"
az group create -n $rg -l $loc --tags project=cloud-computing -o none

step "App Service (B1 Linux) with a placeholder image"
az appservice plan create -g $rg -n plan-sms -l $loc --is-linux --sku B1 -o none
az webapp create -g $rg -p plan-sms -n "$app" --https-only true \
  --container-image-name mcr.microsoft.com/appsvc/staticsite:latest -o none
az webapp config appsettings set -g $rg -n "$app" -o none --settings \
  WEBSITES_PORT=8000 PORT=8000 SEED_DEMO_DATA=true LOG_LEVEL=INFO SECRET_KEY="$(openssl rand -hex 32)"
az webapp config set -g $rg -n "$app" --always-on true --ftps-state Disabled --min-tls-version 1.2 \
  --generic-configurations '{"healthCheckPath": "/health"}' -o none
az webapp log config -g $rg -n "$app" --docker-container-logging filesystem -o none
appId=$(az webapp show -g $rg -n "$app" --query id -o tsv)

step "Identity for GitHub Actions (OIDC, no stored secret)"
az identity create -g $rg -n id-github-actions -l $loc -o none
# Repositories created after 15 July 2026 present a subject that includes numeric IDs.
subject=$(curl -fsS "https://api.github.com/repos/$repo" | jq -r \
  '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id):environment:production"')
az identity federated-credential create -g $rg --identity-name id-github-actions -n github-production \
  --issuer https://token.actions.githubusercontent.com --audiences api://AzureADTokenExchange \
  --subject "$subject" -o none
ghPrincipal=$(az identity show -g $rg -n id-github-actions --query principalId -o tsv)

step "Jenkins VM"
az network nsg create -g $rg -n nsg-jenkins -l $loc -o none
az network nsg rule create -g $rg --nsg-name nsg-jenkins -n Allow-Web --priority 100 \
  --access Allow --protocol Tcp --destination-port-ranges 80 443 --source-address-prefixes Internet -o none
cat > /tmp/cloud-init.yml <<EOF
#cloud-config
package_update: true
packages: [docker.io, docker-buildx, git]
runcmd:
  - fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  - echo '/swapfile none swap sw 0 0' >> /etc/fstab
  - git clone --depth 1 https://github.com/$repo.git /opt/project
  - cd /opt/project/jenkins && bash start.sh $host > /var/log/jenkins-setup.log 2>&1
EOF
az vm create -g $rg -n vm-jenkins -l $loc --image Ubuntu2404 --size Standard_B2als_v2 \
  --storage-sku StandardSSD_LRS --os-disk-size-gb 32 --admin-username azureuser --generate-ssh-keys \
  --nsg nsg-jenkins --nsg-rule NONE --public-ip-sku Standard --public-ip-address-dns-name "$dns" \
  --assign-identity '[system]' --custom-data /tmp/cloud-init.yml -o none
# Stop the VM every night at 19:00 UTC (midnight in Pakistan) to save credit.
az vm auto-shutdown -g $rg -n vm-jenkins --time 1900 -o none
vmPrincipal=$(az vm show -g $rg -n vm-jenkins --query identity.principalId -o tsv)

step "Both identities may manage this one web app and nothing else"
for id in "$ghPrincipal" "$vmPrincipal"; do
  az role assignment create --assignee-object-id "$id" --assignee-principal-type ServicePrincipal \
    --role "Website Contributor" --scope "$appId" -o none
done

step "Done"
echo "APP_HOST=$(az webapp show -g $rg -n "$app" --query defaultHostName -o tsv)"
echo "JENKINS_URL=https://$host"
echo "AZURE_CLIENT_ID=$(az identity show -g $rg -n id-github-actions --query clientId -o tsv)"
