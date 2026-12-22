#!/usr/bin/env bash
# Point the Azure Web App at an image. Both pipelines use this script.
# Needs: an az login, RESOURCE_GROUP, WEBAPP_NAME and IMAGE (repository:tag).
set -euo pipefail
: "${RESOURCE_GROUP:?}" "${WEBAPP_NAME:?}" "${IMAGE:?}"

az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$WEBAPP_NAME" \
  --container-image-name "$IMAGE" --container-registry-url https://index.docker.io --output none
az webapp restart --resource-group "$RESOURCE_GROUP" --name "$WEBAPP_NAME"
echo "Requested deployment of $IMAGE to $WEBAPP_NAME"
