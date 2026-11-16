# Putting Lulia on AWS

**Status: on hold.** Written 2026-11-12. Brian asked for this plan to be saved and the AWS setup held until he is convinced teachers would use Lulia. Nothing described here has been created. Do not start it without his word.

This replaces `docs/PRE_AWS_CHECKLIST.md` as the description of the target; that file still describes Azure.

## What was found

- **Azure.** Lulia never had a domain of its own there. It used the default addresses `ca-lulia-web-dev.…azurecontainerapps.io` and `ca-lulia-api-dev.…azurecontainerapps.io`. Azure was dropped on 2026-11-06 and must not be touched.
- **AWS today.** Two buckets: `lulia-worksheets`, and `lulia-backups` (created 2026-11-15; private, versioned). The second holds `postgres/lulia_db_2026-11-15.dump`, a 6.07 GB `pg_dump -Fc` of the local database, read back end to end before upload; it is the file the "restore the database" step starts from. No compute, database, cache or address.
- **Domain.** Brian owns `luliaclassplan.com`, registered at Squarespace, active, renewing 2027-05-29. Not yet known: whether a Squarespace site is live on it.
- **Credits and budget.** The account has AWS credits (balance and expiry not checked). For the pilot Brian's answer on budget was "More if needed".
- **The repo.** `Dockerfile` (API) and `dashboard/Dockerfile` (Next.js standalone) are ready. `.github/workflows/deploy.yml` is a placeholder. `infra/inngest-task-definition.json` is an old ECS task definition for self-hosted Inngest, and `docs/INNGEST.md` plans "Production (ECS Self-Hosted)". Redis is used by rate limiting and admin sign-in as well as the shelved games.
- **What the Lulia identity can do** (`lulia-dev`, read-only probe on 2026-11-12, always with `--profile lulia`):

| Can see | Refused |
|---|---|
| S3, RDS, ECS, load balancers, CloudWatch Logs, IAM role names | ECR, ACM (certificates), Secrets Manager, Parameter Store, ElastiCache, Route 53, Budgets, Cost Explorer, its own IAM policies |

## The recommended setup

Stage: a solo founder before revenue, with credits. The setup must need no server maintenance; everything is a managed service.

| Part of Lulia | On AWS | Notes |
|---|---|---|
| Website (Next.js), API (FastAPI with Chromium), job runner (Inngest) | ECS Express Mode on Fargate, three services behind one shared load balancer | API about 1 vCPU and 3 GB because it renders PDFs; the other two 0.25 vCPU and 0.5 GB. Inngest stays self-hosted, as the repo already plans. |
| Database | Aurora Serverless v2, PostgreSQL 16 with pgvector, one instance, 0.5 to 4 ACU | Daily automatic backups kept 7 days, deletion protection on. Measured 2026-11-15: the local database is 16 GB, and the `standards` table (all 50 states, with embeddings and their indexes) is 15 GB of it; everything else is under 1 GB. Loading only the states the pilot needs would cut it to a fraction. |
| Files | S3: `lulia-uploads`, `lulia-generated`, `lulia-scans`, `lulia-templates`, `lulia-activities`, plus the existing `lulia-worksheets` | Block Public Access on; the code already serves files through presigned links. |
| Rate limits, admin sign-in, Inngest state | ElastiCache Serverless (Valkey), smallest size | Check first whether rate limiting can run without Redis; if so this can wait. |
| Keys and passwords | Secrets Manager, injected into the containers | The containers get an IAM task role for S3, Bedrock and Polly, so no AWS access keys live in the cloud. |
| Images | ECR, built and pushed by GitHub Actions through an OIDC role | No long-lived keys in GitHub. |
| Address and HTTPS | `app.luliaclassplan.com` (website) and `api.luliaclassplan.com` (API): an ACM certificate on the load balancer, and CNAME records added at Squarespace | The main address is left alone. Express Mode has no custom-domain field; the certificate and a host rule are added to its load balancer afterwards. |
| Network | Default VPC, public subnets, security groups that let only the containers reach the database and cache | No NAT gateway. |
| Guard rails | A budget alert, 30-day log retention, tags `Project=Lulia` and `Environment=prod` on everything | |

### Left out on purpose, and when to add it

| Left out | Add it when |
|---|---|
| A second database copy in another zone | Teachers are paying and would notice an hour of downtime |
| A separate test environment | Someone other than Brian changes the code |
| Private subnets, a NAT gateway, a web firewall | Before a public launch |
| Autoscaling tuning, container insights | The pilot shows real load |

### Cost

Roughly $150 to $180 a month at list prices, paid from credits: containers about $57, load balancer about $25, database from about $50, cache under $10, public addresses about $18, storage, logs and secrets about $10. This is an estimate, not a quote, and the database is the part most likely to move. The Anthropic calls that write each sheet are billed separately, about $0.14 to $0.21 a sheet.

When the credits end, this cost has to be carried by subscriptions: cap the database's top size before that day.

## What only Brian can do

1. Add permissions to `lulia-dev` for ECR, ACM, Secrets Manager and ElastiCache, and either create the three ECS roles (task execution, task, Express infrastructure) or allow `lulia-dev` to create and pass roles named `lulia-*`. The account is shared with other products, so the permissions should be limited to Lulia's names and tags.
2. Check the credits balance and expiry in the billing console.
3. Say whether a site is live on `luliaclassplan.com`.
4. Add the DNS records at Squarespace when they are ready.

## Order of work when this resumes

1. Write the exact permission list for Brian; he applies it.
2. Measure the local database and decide how much of the standards data to load.
3. Create the storage, database, cache and secrets; restore the database.
4. Build and push the two images; create the three services; check the default AWS address works end to end (sign up, make a sheet, print it).
5. Add the certificate and the two addresses; Brian adds the DNS records.
6. Replace the placeholder deploy workflow; set the budget alert.
7. Retire `docs/PRE_AWS_CHECKLIST.md`.

Estimate: two or three working sessions to a first working deployment once step 1 is done.

## Sources checked on 2026-11-12

- [Announcing Amazon ECS Express Mode](https://aws.amazon.com/about-aws/whats-new/2025/11/announcing-amazon-ecs-express-mode)
- [Amazon ECS Express Mode overview](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html)
- [Custom domain on an ECS Express Mode service (Classmethod)](https://dev.classmethod.jp/en/articles/ecs-express-mode-custom-domain-configuration/)
