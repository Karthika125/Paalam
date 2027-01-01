#!/bin/bash
# Install the latest backend release on the Paalam server and restart the API.
# deploy.sh uploads this script next to the release and runs it on the server through SSM:
#   server-update.sh <bucket> <region>
# It never prints the API keys ("set -x" must stay off).
set -euo pipefail
BUCKET=$1
REGION=$2
GEMINI_PARAM=/paalam/gemini-api-key
OPENAI_PARAM=/paalam/openai-api-key

cd /opt/paalam
aws s3 cp "s3://$BUCKET/releases/backend.tar.gz" /tmp/backend.tar.gz --region "$REGION" --only-show-errors
rm -rf backend.new && mkdir backend.new
tar -xzf /tmp/backend.tar.gz -C backend.new
[ -d venv ] || python3.11 -m venv venv
venv/bin/pip install -q --upgrade pip
venv/bin/pip install -q -r backend.new/requirements-textbook.txt -r backend.new/requirements-learning.txt

secret() { aws ssm get-parameter --name "$1" --with-decryption --query Parameter.Value --output text --region "$REGION" 2>/dev/null || true; }
GEMINI_KEY=$(secret "$GEMINI_PARAM")
OPENAI_KEY=$(secret "$OPENAI_PARAM")
umask 077
{
  if [ -n "$GEMINI_KEY" ]; then echo "GEMINI_API_KEY=$GEMINI_KEY"; fi
  if [ -n "$OPENAI_KEY" ]; then echo "OPENAI_API_KEY=$OPENAI_KEY"; fi
  grep -v -E '^(GEMINI_API_KEY|OPENAI_API_KEY|TEXTBOOK_DATA_DIR)=' backend.new/.env.example
  echo "TEXTBOOK_DATA_DIR=/opt/paalam/data"
} > backend.new/.env
unset GEMINI_KEY OPENAI_KEY

rm -rf backend.old
[ -d backend ] && mv backend backend.old
mv backend.new backend
chown -R paalam:paalam /opt/paalam
systemctl restart paalam
echo "paalam release installed"
