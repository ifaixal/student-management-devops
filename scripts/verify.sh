#!/usr/bin/env bash
# Wait until the site is healthy and running the expected commit.
# Usage: verify.sh https://site.azurewebsites.net <git-sha>
set -euo pipefail
url="${1:?site url}"; expected="${2:?git sha}"

for attempt in $(seq 1 40); do
  body="$(curl -fsS --max-time 10 "$url/health" 2>/dev/null || true)"
  if grep -q '"healthy"' <<<"$body" && grep -q "\"$expected" <<<"$body"; then
    echo "Verified after $attempt checks: $body"
    exit 0
  fi
  echo "Check $attempt: ${body:-no answer yet}"
  sleep "${VERIFY_INTERVAL:-10}"
done
echo "Deployment check failed: $url is not serving commit $expected" >&2
exit 1
