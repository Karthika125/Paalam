#!/usr/bin/env bash
# Delete everything Paalam created in AWS, then check that nothing is left.
#
#   deploy/aws/destroy.sh            # asks for confirmation
#   deploy/aws/destroy.sh --yes      # no prompt
#
# What is removed:
#   1. the S3 bucket's contents (CloudFormation cannot delete a non-empty bucket)
#   2. the CloudFormation stack "paalam": VPC, subnet, route table, internet gateway,
#      security group, IAM role and instance profile, EC2 server and its disk,
#      Elastic IP, Cloudflare prefix list and S3 bucket
#   3. the SSM parameters /paalam/gemini-api-key and /paalam/openai-api-key (created outside the stack)
# Nothing else in the account is touched: every step targets these names only.
set -euo pipefail
# Git Bash on Windows rewrites arguments that start with "/" into Windows paths; turn that off.
export MSYS_NO_PATHCONV=1

STACK=paalam
REGION=ap-southeast-2
PARAM=/paalam/gemini-api-key
OPENAI_PARAM=/paalam/openai-api-key
# The AWS account these scripts may touch: PAALAM_AWS_ACCOUNT, or the account id in
# deploy/aws/.account (git-ignored, so the public repo does not publish it).
EXPECTED_ACCOUNT=${PAALAM_AWS_ACCOUNT:-$(tr -d ' \r\n' < "$(dirname "$0")/.account" 2>/dev/null || true)}
if [ -z "$EXPECTED_ACCOUNT" ]; then
  echo "Set PAALAM_AWS_ACCOUNT or put the AWS account id in deploy/aws/.account." >&2
  exit 1
fi
aws_() { aws --region "$REGION" "$@"; }

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
if [ "$ACCOUNT" != "$EXPECTED_ACCOUNT" ]; then
  echo "Refusing: signed in to account $ACCOUNT, expected $EXPECTED_ACCOUNT." >&2
  exit 1
fi

if [ "${1:-}" != "--yes" ]; then
  read -r -p "Delete the Paalam stack and all its data in $ACCOUNT/$REGION? Type 'delete paalam': " answer
  [ "$answer" = "delete paalam" ] || { echo "Cancelled."; exit 1; }
fi

if aws_ cloudformation describe-stacks --stack-name "$STACK" >/dev/null 2>&1; then
  BUCKET=$(aws_ cloudformation describe-stack-resource --stack-name "$STACK" --logical-resource-id ReleaseBucket \
    --query "StackResourceDetail.PhysicalResourceId" --output text 2>/dev/null || true)
  if [ -n "$BUCKET" ] && [ "$BUCKET" != "None" ] && aws_ s3api head-bucket --bucket "$BUCKET" >/dev/null 2>&1; then
    echo "== Emptying s3://$BUCKET"
    aws_ s3 rm "s3://$BUCKET" --recursive --only-show-errors
  fi
  echo "== Deleting stack $STACK"
  aws_ cloudformation delete-stack --stack-name "$STACK"
  aws_ cloudformation wait stack-delete-complete --stack-name "$STACK"
else
  echo "== Stack $STACK does not exist"
fi

for param in "$PARAM" "$OPENAI_PARAM"; do
  if aws_ ssm get-parameter --name "$param" >/dev/null 2>&1; then
    echo "== Deleting SSM parameter $param"
    aws_ ssm delete-parameter --name "$param"
  fi
done

echo "== Checking for leftovers tagged Project=paalam"
LEFT=$(
  aws_ resourcegroupstaggingapi get-resources --tag-filters Key=Project,Values=paalam \
    --query "ResourceTagMappingList[].ResourceARN" --output text
  aws --region us-east-1 resourcegroupstaggingapi get-resources --tag-filters Key=Project,Values=paalam \
    --query "ResourceTagMappingList[].ResourceARN" --output text
)
LEFT=$(echo "$LEFT" | tr '\t' '\n' | grep -v '^$' || true)
if [ -n "$LEFT" ]; then
  # The tagging index can lag a few minutes behind deletions; re-run to confirm.
  echo "Still listed (may be the tag index lagging; re-run in a few minutes):"
  echo "$LEFT"
  exit 2
fi
echo "Nothing tagged Project=paalam remains. Paalam is fully removed."
