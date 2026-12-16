#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: $0 <pr-number>" >&2
  exit 1
fi

BASE_DOMAIN="${PREVIEW_BASE_DOMAIN:-127-0-0-1.sslip.io}"
echo "http://pr-$1.${BASE_DOMAIN}"
