#!/usr/bin/env bash
# Build the Paalam app and deploy it to Cloudflare Pages (project "paalam").
# The Pages function in frontend/functions forwards /api/* to the AWS API set as
# API_ORIGIN in frontend/wrangler.toml.
#
#   deploy/cloudflare/deploy.sh
#
# Needs a Cloudflare login first: npx wrangler login (opens a browser).
set -euo pipefail

PROJECT=paalam
REPO=$(git rev-parse --show-toplevel)
cd "$REPO/frontend"
wrangler() { npx --yes wrangler@4 "$@"; }

if [ -n "$(git status --porcelain -- .)" ]; then
  echo "Note: frontend/ has uncommitted changes; they will be deployed too." >&2
fi

# Warn if wrangler.toml points somewhere other than the live AWS stack.
if command -v aws >/dev/null 2>&1; then
  live=$(MSYS_NO_PATHCONV=1 aws cloudformation describe-stacks --region ap-southeast-2 --stack-name paalam \
    --query "Stacks[0].Outputs[?OutputKey=='ApiOrigin'].OutputValue" --output text 2>/dev/null || true)
  if [ -n "$live" ] && ! grep -q "API_ORIGIN = \"$live\"" wrangler.toml; then
    echo "WARNING: wrangler.toml API_ORIGIN differs from the stack's ApiOrigin ($live)." >&2
  fi
fi

echo "== Building (same-origin /api through the Pages function)"
npm ci --no-audit --no-fund --silent
VITE_API_BASE_URL= VITE_USE_MOCKS=false npm run build --silent

if ! wrangler pages project list 2>/dev/null | grep -q -w "$PROJECT"; then
  echo "== Creating Pages project $PROJECT"
  wrangler pages project create "$PROJECT" --production-branch main
fi

echo "== Deploying to Cloudflare Pages"
wrangler pages deploy --project-name "$PROJECT" --branch main --commit-dirty=true
