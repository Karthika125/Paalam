# Paalam hosting

The app is served by **Cloudflare Pages** at https://paalam.pages.dev. The API runs on **AWS** as one CloudFormation stack, `paalam`, in `ap-southeast-2` (Sydney).

```
student's browser ──HTTPS──> Cloudflare Pages (paalam.pages.dev)
                               ├── /*      built frontend
                               └── /api/*  Pages function ──HTTP :8080──> EC2 t3.small (uvicorn, own VPC)
```

## AWS: the API stack

The stack shares an AWS account with another project, so it is kept fully separate. It has its own VPC (10.42.0.0/16), subnet, route table, internet gateway, security group, IAM role, EC2 server, Elastic IP and S3 bucket. Every resource is tagged `Project=paalam`.

- **Only Cloudflare can reach the server.** The security group allows port 8080 only from Cloudflare's published IPv4 ranges (the stack's `paalam-cloudflare-ipv4` prefix list). `deploy.sh` warns if Cloudflare's list changes. There is no SSH; shell access is through SSM Session Manager.
- **Why port 8080 and plain HTTP:** Cloudflare Workers can only fetch plain HTTP on a few ports, and without a domain there is no certificate for the server. Browsers still reach Paalam only over HTTPS.
- **Why not CloudFront:** the account must be verified by AWS Support before it can create CloudFront resources.
- **The API keys** are SSM SecureStrings, `/paalam/openai-api-key` and `/paalam/gemini-api-key`, copied from `backend/.env` by `deploy.sh` (either may be absent). They are the only things outside the stack, and the server's role can read those two parameters and nothing else.
- **Installing a release:** `deploy.sh` uploads the backend and `deploy/aws/server-update.sh` to the bucket and runs the script on the server through SSM. The script writes the server's `.env` from `.env.example` plus the keys.
- **One uvicorn worker:** textbook processing uses in-process locks.
- **Uploaded textbooks live on the server's disk** (`/opt/paalam/data`). They are lost if the server is replaced or the stack is deleted.
- **Cost:** about US$22 a month (t3.small, public IP, 20 GB disk).

Run these from the repo root in Git Bash, with AWS CLI credentials for the account. First put the AWS account id in `deploy/aws/.account` (git-ignored) or set `PAALAM_AWS_ACCOUNT`; the scripts refuse to touch any other account.

```bash
deploy/aws/deploy.sh               # create or update the stack, install the backend at HEAD
deploy/aws/deploy.sh --rotate-key  # also re-upload OPENAI_API_KEY and GEMINI_API_KEY from backend/.env
deploy/aws/destroy.sh              # delete everything, then check nothing tagged Project=paalam is left
```

`deploy.sh` refuses to run if `backend/` has uncommitted changes, or if the CLI is signed in to a different account. On updates it uploads the new release, installs it on the server through SSM and checks `/api/health` from the server itself. It prints the `ApiOrigin` to use in Cloudflare.

## Cloudflare: the app

`frontend/wrangler.toml` holds the Pages settings, including `API_ORIGIN`, which is the stack's `ApiOrigin` output. `frontend/functions/api/[[path]].js` forwards `/api/*` there, so the app calls `/api` on its own domain and needs no CORS settings.

```bash
npx wrangler login                 # once, opens the browser
deploy/cloudflare/deploy.sh        # build the frontend and publish it to the "paalam" project
```

To remove the app: `npx wrangler pages project delete paalam`.
