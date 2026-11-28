# AWS hosting and the current temporary configuration

**AWS is the project's intended hosting platform.** RDS/VPC/Lambda/DynamoDB/SQS are not a throwaway architecture introduced only for the faculty demo. However, `sam-template.yaml` currently uses **disposable demo/trial settings**, not persistent-data or production protections. The maintainer explicitly included the private Option A deployment fixes in PR #8. This replaces the previous template's externally supplied `DatabaseUrl` parameter; existing deployment commands need the parameters below. Local/container `DATABASE_URL` connections still work.

## Before and after

| Concern | Previous external-database pattern | Current AWS configuration |
| --- | --- | --- |
| Scheme database | Existing PostgreSQL, such as the Docker container on the project's VM; SAM receives its URL | Stack-owned private RDS PostgreSQL 16 with pgvector |
| Database management | VM/container storage, patches, backups, and connectivity managed separately | RDS manages the database service; this trial deliberately disables backups/protection |
| Lambda connectivity | No VPC connection provisioned by the old template; supplied database must already be reachable | Lambda connects to RDS inside private subnets; NAT supplies outbound internet access |
| Session and job roles | DynamoDB sessions/working memory and SQS jobs | Unchanged: neither replaces the PostgreSQL scheme database |
| Bot capabilities | Conversation, recommendations, guidance, voice, and memory | Same capabilities; hosting alone does not improve factual correctness |
| Idle cost | Existing VM/database cost plus bot resources | Explicit RDS, NAT, storage and public-IP charges; private networking is not cheaper by itself |
| Normal updates | Existing external database remains independently managed | Lambda-only updates can retain RDS; database replacement or stack deletion erases trial data |
| Direct administration | Depends on VM/container access and network configuration | No public RDS endpoint; use an approved private access path for administration |

The old VM's exact historical network exposure was not re-verified. No controlled before/after benchmark establishes a latency improvement. Private RDS does **not** make API Gateway private. A future long-lived AWS deployment should keep this architecture while deliberately adding backups, retention/deletion safeguards, migration/restore procedures, and availability/cost controls appropriate to its workload.

## Storage and cost

- Private, encrypted PostgreSQL 16/pgvector on single-AZ RDS holds the scheme catalogue, documents, offices, rejection rules, and embeddings. VPC-connected Lambdas access it with Secrets Manager credentials and certificate/hostname-verified TLS using the bundled AWS `ap-south-1` CA certificates.
- DynamoDB holds chat sessions and working memory, **not schemes**. Both API and worker explicitly use `SESSION_STORE_BACKEND=dynamodb`. SQS holds memory-job references, with a DLQ for failures. These roles are unchanged from the intended architecture.
- One NAT gateway provides outbound access for external AI, embeddings, speech, Telegram, and AWS APIs. The existing VPC/public subnet must have working internet routing; the two new private subnets must have non-overlapping CIDRs and different availability zones in that VPC.
- RDS, NAT, and the public IPv4 address cost money while idle. Private networking improves isolation; it is **not** a cost-saving substitute for tearing the stack down. Keep the deployment window short and retain the account's budget alerts. No price or credit balance is guaranteed here.

**Data-loss warning:** RDS has zero backup retention, no deletion protection, and `DeletionPolicy`/`UpdateReplacePolicy: Delete`. Stack deletion or database replacement deletes its deployed data without a final snapshot. DynamoDB sessions are also disposable. Repository `data/*.json` files are unaffected and can seed the next demo, but database-only edits and generated vectors are not backed up there. Review change sets before updating; do not store real applicant information or any irreplaceable work in this stack.

## Prepare a clean build (no deployment)

From the repository, with dependencies installed, choose a **new path outside it**:

```bash
python scripts/stage_aws_source.py ../dss-demo-source.zip
python -m zipfile -e ../dss-demo-source.zip ../dss-demo-source
sam build --use-container --template-file ../dss-demo-source/sam-template.yaml --build-dir ../dss-demo-build
```

Build from that clean directory, **not the working tree**. The staging script allowlists runtime Python, prompt text, catalogue JSON, the SQL initializer, the public RDS trust bundle, and dependency/template files. It excludes local environment files, AWS credentials, debug/rotation utilities, and previous builds, refuses missing inputs, and never overwrites an existing source ZIP. Inspect the resulting Lambda ZIPs as well; never upload `.env*`, `aws-credentials.env`, private keys, real sessions, or local debugging artifacts.

The public RDS trust bundle is also included in the wheel. It is regional; changing AWS region needs the corresponding reviewed trust bundle. The seeder is a Lambda-only operational entrypoint packaged with `scripts/` and SQL, not an additional application consumer lifecycle.

## Parameters and initialization

Supply `Stage` (use `dev` for a demo), `VpcId`, `PublicSubnetId`, `PrivateSubnetAAZ`, `PrivateSubnetBAZ`, and unused `PrivateSubnetACidr`/`PrivateSubnetBCidr` ranges. The template does not provision or modify the VPC's internet gateway or public route table. The instance class defaults to `db.t4g.micro`; the database name defaults to `delhi_scheme_saathi`.

Use freshly rotated Telegram/provider credentials. Supply the required `ChatApiKey` and `TelegramWebhookSecret` through a private operator environment, never tracked files or shell-history arguments. The chat key must be at least 16 characters; the webhook secret is 16–256 ASCII letters, digits, underscores or hyphens. This wires the existing header checks; it does not implement ADR-0003 or change Telegram's webhook automatically.

Bedrock defaults to `global.amazon.nova-2-lite-v1:0` and the demo's Grok fallback to `grok-4.20-0309-non-reasoning`. These are deployment parameters; application settings retain their original model defaults. The global Bedrock profile does not guarantee India-only processing. External providers and Bedrock require their own access, quotas, and billing.

After a maintainer-controlled deployment, invoke the private `DatabaseSeederFunctionName` output once before sending bot traffic. It creates the existing schema only on a fresh database and transactionally upserts the bundled catalogue; repeat calls are supported. It verifies the connection uses TLS and closes it on failure. It is **not a schema migration system** and does not reconcile deleted catalogue IDs or repair stale provenance.

The stack avoids an account-wide API Gateway logging-role change. Lambda logs and the Lambda error alarm remain; API Gateway access logs are not enabled by this template. The API and worker need no public network interfaces. Their IAM roles and the seeder are stack-owned.

## Demonstration and shutdown

Use the repository's genuine scheme data with invented applicant profiles/messages. Check connected `/health`, catalogue counts, authenticated chat, several text/callback turns, provider fallback, worker progress, and Telegram delivery. An HTTP 200 alone does not establish factual correctness. The known admission-prerequisite, conditional-benefit, and hypothetical-fact defects remain a separate behavior-change task; present recommendations as guidance, not an official eligibility decision.

Before teardown, disable only the webhook belonging to this demo, drain/check the queues, and deliberately export any non-sensitive database-only work you need. Delete only the identified project stack and its owned storage/artifacts; verify RDS, NAT/EIP, functions, queues, tables, secrets, and buckets are gone so idle charges stop. Do not use the legacy `scripts/rapid_redeploy.sh` for this template: it embeds the old deployment contract and deletes a session. The interactive local operator tool is separate and is not part of this repository.

Preparing or validating this template does not deploy it. [PR #8](https://github.com/Vansh-Sharma27/delhi-scheme-saathi-2.0/pull/8) distinguishes the prior live trial, current disposable PostgreSQL/Moto tests, and any later demo deployment.
