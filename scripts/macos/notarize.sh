#!/usr/bin/env bash
# Submit an artifact to Apple's notarization service and require "Accepted".
# Usage: notarize.sh <artifact>
# Credentials come from APPLE_ID, APPLE_APP_SPECIFIC_PASSWORD, and APPLE_TEAM_ID.
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <artifact>" >&2
  exit 2
fi
artifact="$1"
if [ ! -e "$artifact" ]; then
  echo "Error: notarization artifact not found: ${artifact}" >&2
  exit 1
fi

result="$(xcrun notarytool submit "$artifact" \
  --apple-id "$APPLE_ID" \
  --password "$APPLE_APP_SPECIFIC_PASSWORD" \
  --team-id "$APPLE_TEAM_ID" \
  --wait --output-format json)"
echo "$result"
submission_id="$(printf '%s' "$result" | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
status="$(printf '%s' "$result" | python -c 'import json,sys; print(json.load(sys.stdin)["status"])')"
if [ "$status" != "Accepted" ]; then
  echo "Error: notarization of ${artifact} finished with status '${status}'." >&2
  xcrun notarytool log "$submission_id" \
    --apple-id "$APPLE_ID" \
    --password "$APPLE_APP_SPECIFIC_PASSWORD" \
    --team-id "$APPLE_TEAM_ID" || true
  exit 1
fi
