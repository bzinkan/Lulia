# Putting Lulia on AWS

**Status (2026-11-22): live at `https://lulialessonlab.com`, with Google sign-in and sign-up open to anyone.** Every step below is done except step 5 (Brian's CDN grant), which is needed only before a future change to the file CDN. To put Coming Soon back, set `cutover_dns = false`, then plan and apply. Brian chose this flow after comparing it with SchoolPilot's: keep SchoolPilot's design, without its 7,000-line deploy script or its SOC 2 tooling.

This replaces `docs/PRE_AWS_CHECKLIST.md`, which still describes Azure.

## The release flow

Pull request → automatic tests → merge → press **Deploy** in GitHub → build → database snapshot → database update → gradual rollout → automatic test → automatic rollback if it fails.

- **Tests** (`.github/workflows/ci.yml`): the API suite on a clean database, the dashboard build, Terraform checks, the file gate's test and a secret scan.
- **Deploy** (`.github/workflows/deploy.yml`) starts only by hand, only from `main`, only for a commit whose tests passed. GitHub signs in to AWS with a short-lived role, so no AWS keys are stored there.
- **`infra/scripts/deploy.py`** snapshots the database (keeping the last five pre-deploy snapshots), runs migrations as a one-off task, rolls out the API and then the website, and runs `infra/scripts/smoke.py`. If anything after the migration fails, the services return to the previous version. A database change is not undone automatically; the snapshot named in the failure message is the way back.

## What runs

| Part | On AWS | Size |
|---|---|---|
| API (FastAPI with Chromium) | ECS Fargate | 1 vCPU, 3 GB |
| Website (Next.js) | ECS Fargate | 0.25 vCPU, 0.5 GB |
| Job runner (Inngest) | ECS Fargate, reached only inside Lulia's network | 0.5 vCPU, 1 GB |
| Database | RDS PostgreSQL 16 with pgvector, private, TLS required, backups kept 14 days, deletion protection on | `db.t4g.medium` |
| Cache | ElastiCache Redis 7.1 with TLS | `cache.t4g.micro` |
| Files | S3 (`lulia-uploads`, `-generated`, `-scans`, `-templates`, `-activities`), all private | |
| Public files | CloudFront at `files.lulialessonlab.com`, with a gate that serves only named folders and never scans, coded sheets or answer keys | |
| Keys | SSM Parameter Store under `/lulia/prod/` | |
| Addresses | `preview.`, `api.` and `files.lulialessonlab.com`; the main address moves last | |
| Guard rails | Alarms and a $250 budget alert to email, 30-day logs, `Project=Lulia` tags | |

Lulia has its own network, servers and database inside the shared account. `lulia-dev` can create only Lulia-named resources, cannot change another product's network, and every role it creates sits inside the `lulia-permissions-boundary` policy.

## Sign-up and production safety

Sign-up is open in production (`SIGNUPS_OPEN=true`), and the Super Admin can switch it to approval. The API refuses to start with unsafe settings (`tools/runtime_config.py`), hides its API docs and never migrates on boot.

## Password sign-in and reset emails (Phase 65)

Teachers can sign in with Google or with an email and password. Forgotten passwords are reset by a link sent from `noreply@lulialessonlab.com` through Amazon SES. Terraform sets `PASSWORD_SIGNIN_ENABLED`, `EMAIL_BACKEND=ses` and `EMAIL_FROM` on the API (`var.password_signin`, default on), and the API will not start with password sign-in on and no SES. The Super Admin console stays Google-only.

To switch it on, in this order:

1. **Brian:** run `.\infra\bootstrap\grant_access.ps1` again. It adds SES to the permission boundary (the API may send only as `noreply@lulialessonlab.com`) and lets `lulia-dev` manage the `lulialessonlab.com` SES identity.
2. Plan and apply Terraform. It adds the SES domain identity and its three DKIM records in Route 53, the API's send permission, and the three settings. The domain's existing mail records stay as they are: SPF `-all` and strict DMARC still pass, because SES signs with the domain's own DKIM key. SES shows the domain as verified within about an hour.
3. **Brian:** ask AWS for SES production access (console: SES → Account dashboard → Request production access; mail type Transactional, website `https://lulialessonlab.com`, use: password reset links for teachers who signed up, about 50 a day, no marketing). Production access belongs to the whole account, which SchoolPilot shares; today the account is still in the sandbox. **Until it is granted, reset emails reach only addresses verified in SES**, so a teacher's reset will not arrive. Sign-up and sign-in work either way.
4. Run **Deploy** so the API picks up the settings.
5. Test on the live site: create a password account, sign out, use "Forgot password?", and follow the email.

To turn password sign-in off again, set `password_signin = false` in `terraform.tfvars`, plan, apply and Deploy. Existing passwords stay stored and work again when it is turned back on.

## The first deployment

Steps marked **Brian** need his login or his word. Every `aws` command uses `--profile lulia`.

1. **Brian:** check the AWS credit balance and expiry in the billing console.
2. **Brian:** run the permission grant from a terminal signed in with a login that can change IAM.

   ```powershell
   .\infra\bootstrap\grant_access.ps1
   ```

3. Create the Terraform state bucket: `.\infra\bootstrap\create_state_bucket.ps1`.
4. Copy `infra/terraform/terraform.tfvars.example` to `terraform.tfvars` (gitignored) and fill it in. Run Terraform through `infra/scripts/tf.ps1`, which uses Lulia's login: `.\infra\scripts\tf.ps1 init`, then `.\infra\scripts\tf.ps1 plan -out plan.tfplan`. Read the plan. **Brian** approves the spending, then `.\infra\scripts\tf.ps1 apply plan.tfplan`. Services start at zero, and the main address is not touched.
5. **Brian:** run the grant again with the file CDN's id from the Terraform output, so later changes can reach that one distribution: `.\infra\bootstrap\grant_access.ps1 -CdnId <id>`.
6. Copy the model keys into SSM: `python infra/scripts/push_secrets.py --admin-email <address>`.
7. In GitHub, create the `production` environment with Brian as required reviewer, and set the variable `AWS_DEPLOY_ROLE_ARN` from the Terraform output.
8. Merge to `main`, wait for the tests, and run **Deploy** with **prepare only** ticked. It builds the images and stops before the database.
9. Load the shared data (below).
10. Run **Deploy** normally, then test the real app at `https://preview.lulialessonlab.com`.
11. **Brian** says go. Set `cutover_dns = true`, plan and apply. `lulialessonlab.com` now shows Lulia.

## Loading the shared data

`scripts/prod_seed.py` copies only what every teacher shares: standards for the chosen states plus the national set, the open textbooks (OpenStax, LibreTexts, Library of Congress), published prebuilt activities and feature flags. It never copies a teacher, class, student, sheet, grade or upload, and the test accounts stay local. Loading only adds rows, so a state can be added later by running it again. For Ohio plus the national set, the bundle is about 560 MB and the new database about 1.3 GB, against 16 GB for the local one.

```powershell
docker compose exec api python scripts/prod_seed.py export --out /tmp/seed --states OH
```

Copy `/tmp/seed` out of the container, upload it to `s3://lulia-backups/seed/<date>/` with `--profile lulia`, then start the load:

```powershell
python infra/scripts/run_seed.py --prefix seed/<date>
```

Not copied, and Brian's call before a wider launch: his own teaching archive and the K-8 reference samples. Generation still works without them, but the sheets lose those worked examples of shape (decision 22), and whether the samples may be used in a hosted product has not been checked.

## Cost

Roughly $150 to $180 a month at list prices, paid from credits while they last. This is an estimate, not a quote. Model calls are billed separately.

## Left out on purpose

| Left out | Add it when |
|---|---|
| A second database copy in another zone | Teachers are paying and would notice an hour of downtime |
| A separate test environment | Someone other than Brian changes the code |
| A web firewall | Before Lulia is promoted publicly |
| Autoscaling | Real use shows the load |
