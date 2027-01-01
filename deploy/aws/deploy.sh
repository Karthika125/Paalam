#!/usr/bin/env bash
# Deploy the Paalam API to AWS (ap-southeast-2) as one CloudFormation stack.
# The app itself is served by Cloudflare Pages (see deploy/cloudflare/).
# Creates the stack on the first run, updates it afterwards. Deploys the committed
# backend code at HEAD (backend/ must have no uncommitted changes).
#
#   deploy/aws/deploy.sh               # create or update, upload, restart, health check
#   deploy/aws/deploy.sh --rotate-key  # also re-upload the Gemini key from backend/.env
#
# Env overrides: AWS_PROFILE, PAALAM_AWS_ACCOUNT (else deploy/aws/.account), the account this may touch.
set -euo pipefail
# Git Bash on Windows rewrites arguments that start with "/" (like /paalam/gemini-api-key)
# into Windows paths before they reach aws.exe. Turn that off.
export MSYS_NO_PATHCONV=1

STACK=paalam
REGION=ap-southeast-2
PARAM=/paalam/gemini-api-key
# The AWS account these scripts may touch: PAALAM_AWS_ACCOUNT, or the account id in
# deploy/aws/.account (git-ignored, so the public repo does not publish it).
EXPECTED_ACCOUNT=${PAALAM_AWS_ACCOUNT:-$(tr -d ' \r\n' < "$(dirname "$0")/.account" 2>/dev/null || true)}
if [ -z "$EXPECTED_ACCOUNT" ]; then
  echo "Set PAALAM_AWS_ACCOUNT or put the AWS account id in deploy/aws/.account." >&2
  exit 1
fi
ROTATE_KEY=false
[ "${1:-}" = "--rotate-key" ] && ROTATE_KEY=true

REPO=$(git rev-parse --show-toplevel)
cd "$REPO"
winpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi; }
# A C:/... style path on Windows, so native tools (git.exe, aws.exe) can open it even
# with path rewriting turned off.
WORK=$(winpath "$(mktemp -d)")
trap 'rm -rf "$WORK"' EXIT
aws_() { aws --region "$REGION" "$@"; }
log() { printf '\n== %s\n' "$*"; }

# --- 0. safety checks -------------------------------------------------------------------
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
if [ "$ACCOUNT" != "$EXPECTED_ACCOUNT" ]; then
  echo "Refusing to deploy: signed in to account $ACCOUNT, expected $EXPECTED_ACCOUNT." >&2
  exit 1
fi
if [ -n "$(git status --porcelain -- backend)" ]; then
  echo "Refusing to deploy: backend/ has uncommitted changes." >&2
  exit 1
fi
echo "Account $ACCOUNT, region $REGION, stack $STACK, commit $(git rev-parse --short HEAD)"

# Warn (do not fail) if Cloudflare's published ranges no longer match the template.
if published=$(curl -fsS --max-time 15 https://www.cloudflare.com/ips-v4 2>/dev/null); then
  template=$(grep -o -E 'Cidr: [0-9./]+' deploy/aws/template.yaml | cut -d' ' -f2 | sort)
  if [ "$(echo "$published" | tr -d '\r' | grep -v '^$' | sort)" != "$template" ]; then
    echo "WARNING: Cloudflare's IPv4 ranges changed; update CloudflarePrefixList in template.yaml." >&2
  fi
fi

# --- 1. Gemini key in SSM (SecureString, outside the stack) ------------------------------
if $ROTATE_KEY || ! aws_ ssm get-parameter --name "$PARAM" >/dev/null 2>&1; then
  log "Storing the Gemini key from backend/.env in SSM $PARAM (value not printed)"
  KEYFILE="$WORK/key"
  sed -n 's/^GEMINI_API_KEY=//p' backend/.env | head -n 1 | tr -d '\r\n' | sed -e 's/^"//' -e 's/"$//' > "$KEYFILE"
  if [ ! -s "$KEYFILE" ]; then echo "GEMINI_API_KEY is missing from backend/.env" >&2; exit 1; fi
  if aws_ ssm get-parameter --name "$PARAM" >/dev/null 2>&1; then
    aws_ ssm put-parameter --name "$PARAM" --type SecureString --overwrite --value "file://$KEYFILE" >/dev/null
  else
    aws_ ssm put-parameter --name "$PARAM" --type SecureString \
      --value "file://$KEYFILE" --tags Key=Project,Value=paalam >/dev/null
  fi
  rm -f "$KEYFILE"
fi

# --- 2. package the backend ----------------------------------------------------------
log "Packaging backend at HEAD"
git archive --format=tar.gz -o "$WORK/backend.tar.gz" HEAD:backend

# --- 3. create or update the stack ---------------------------------------------------
if aws_ cloudformation describe-stacks --stack-name "$STACK" >/dev/null 2>&1; then
  MODE=update
  log "Updating stack $STACK"
  if ! out=$(aws_ cloudformation update-stack --stack-name "$STACK" \
      --template-body file://deploy/aws/template.yaml \
      --capabilities CAPABILITY_IAM --tags Key=Project,Value=paalam 2>&1); then
    if echo "$out" | grep -q "No updates are to be performed"; then
      echo "Template unchanged."
      MODE=release-only
    else
      echo "$out" >&2; exit 1
    fi
  fi
else
  MODE=create
  log "Creating stack $STACK"
  # Keep failed resources for inspection; destroy.sh cleans up either way.
  aws_ cloudformation create-stack --stack-name "$STACK" \
    --template-body file://deploy/aws/template.yaml \
    --capabilities CAPABILITY_IAM --tags Key=Project,Value=paalam >/dev/null
fi

# --- 4. upload the release as soon as the bucket exists -------------------------------
log "Waiting for the bucket"
BUCKET=""
for _ in $(seq 1 60); do
  BUCKET=$(aws_ cloudformation describe-stack-resource --stack-name "$STACK" --logical-resource-id ReleaseBucket \
    --query "StackResourceDetail.PhysicalResourceId" --output text 2>/dev/null || true)
  [ -n "$BUCKET" ] && [ "$BUCKET" != "None" ] && aws_ s3api head-bucket --bucket "$BUCKET" >/dev/null 2>&1 && break
  BUCKET=""
  sleep 10
done
[ -n "$BUCKET" ] || { echo "Bucket was not created." >&2; exit 1; }

log "Uploading backend release to s3://$BUCKET"
aws_ s3 cp "$WORK/backend.tar.gz" "s3://$BUCKET/releases/backend.tar.gz" --only-show-errors

# --- 5. wait for the stack -----------------------------------------------------------
if [ "$MODE" = create ]; then
  log "Waiting for stack creation"
  aws_ cloudformation wait stack-create-complete --stack-name "$STACK"
elif [ "$MODE" = update ]; then
  log "Waiting for stack update"
  aws_ cloudformation wait stack-update-complete --stack-name "$STACK"
fi
out() { aws_ cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API_ORIGIN=$(out ApiOrigin); INSTANCE=$(out InstanceId)

# run_on_server <command>: run a shell command on the server through SSM, print its output.
run_on_server() {
  local cmd status
  cmd=$(aws_ ssm send-command --instance-ids "$INSTANCE" --document-name AWS-RunShellScript \
    --comment "paalam $(git rev-parse --short HEAD)" \
    --parameters "commands=[\"$1\"]" --query Command.CommandId --output text)
  for _ in $(seq 1 90); do
    status=$(aws_ ssm get-command-invocation --command-id "$cmd" --instance-id "$INSTANCE" \
      --query Status --output text 2>/dev/null || echo Pending)
    case "$status" in Pending|InProgress|Delayed) sleep 10 ;; *) break ;; esac
  done
  aws_ ssm get-command-invocation --command-id "$cmd" --instance-id "$INSTANCE" \
    --query "[StandardOutputContent,StandardErrorContent]" --output text
  [ "$status" = Success ]
}

log "Waiting for the server to register with SSM"
for _ in $(seq 1 60); do
  online=$(aws_ ssm describe-instance-information --filters "Key=InstanceIds,Values=$INSTANCE" \
    --query "InstanceInformationList[0].PingStatus" --output text 2>/dev/null || true)
  [ "$online" = Online ] && break
  sleep 10
done

# --- 6. on updates, install the new release on the running server ---------------------
if [ "$MODE" != create ]; then
  log "Installing the release on $INSTANCE"
  run_on_server /opt/paalam/bin/update.sh || { echo "Release install failed." >&2; exit 1; }
fi

# --- 7. health check from the server itself (its firewall only admits Cloudflare) ------
log "Waiting for the API (first boot installs Python packages, about 5 to 10 minutes)"
for _ in $(seq 1 40); do
  if run_on_server "curl -fsS --max-time 5 http://localhost:8080/api/health" 2>/dev/null | grep -q '"ok"'; then
    echo "API is up."
    log "Done. Set API_ORIGIN in the Cloudflare Pages project to: $API_ORIGIN"
    exit 0
  fi
  sleep 15
done
echo "API did not come up; check it with: aws ssm start-session --target $INSTANCE --region $REGION" >&2
exit 1
