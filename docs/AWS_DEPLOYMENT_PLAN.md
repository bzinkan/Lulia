# Putting Lulia on AWS

**Status (2026-11-22): live at `https://lulialessonlab.com`, with Google sign-in and sign-up open to anyone.** Every step below is done except step 5 (Brian's CDN grant), which is needed only before a future change to the file CDN. To put Coming Soon back, set `cutover_dns = false`, then plan and apply. Brian chose this flow after comparing it with SchoolPilot's: keep SchoolPilot's design, without its 7,000-line deploy script or its SOC 2 tooling.

This replaces `docs/PRE_AWS_CHECKLIST.md`, which still describes Azure.

## Teacher isolation cutover

This is a one-time maintenance release. Rehearse the complete procedure on a protected restore first. Leave subscriptions and credit packs disabled. A successful local suite does not establish historical isolation.

1. Preserve available logs and take a verified snapshot before changing credentials or ownership. Run the [aggregate reconciliation](../scripts/review_billing_isolation.sql) with complete visibility and follow the [Stripe checklist](STRIPE_SETUP.md). Stop on duplicates, unknown ownership or period discrepancies. Retain evidence for review. Access counts alone cannot establish which teacher owned a document.
2. Confirm push CI on the exact main SHA. Verify the Lulia IAM identity with `aws sts get-caller-identity --profile lulia`. Use `infra/scripts/tf.ps1` for Terraform. Review the plan for unintended replacements, particularly the database, storage and CloudFront. Set `enable_isolation_maintenance` and `keep_legacy_db_access` during preparation. Target the maintenance definitions, generated parameters, legacy URI move and execution secrets first. Provision the independent recovery key outside Terraform. Keep the current Inngest task in place until the new job database login works. Keep secrets out of shell history and build logs.

   Run Deploy in prepare-only mode to publish the reviewed images. Use that exact API image for the private maintenance tasks in the API network. Run the pre-cutover audit and require all 14 billing counts to be zero. After migration and repair, run the smoke provisioner first in read-only mode, then with `--apply`, then read-only again. Verify both synthetic teachers and their private worksheets. Terraform retains their six settings in Parameter Store. Run the post-cutover audit and require zero visibility failures with every teacher checked. Retire the temporary roles and registrations after verification.
3. Pause traffic and scheduling, drain existing workers including legacy uploads and plan approvals, and stop writers. Restrict the old file paths and invalidate caches per [Private files and Community copies](PRIVATE_FILE_CUTOVER.md). Confirm the two databases are dedicated to this service. Inventory existing non-owner database grants and preserve any required backup or reporting access explicitly.
4. **Before migration 0076**, use a one-time operator task in the private network. Supply `DB_HOST`, `DB_PORT`, the current owner credentials and the independent `RUNTIME_DB_PASSWORD`, `MIGRATION_DB_PASSWORD` and `JOB_DB_PASSWORD` from the approved secret store. Run `python -m scripts.provision_database_roles` to check ownership and review counts. Then run the same tool with `--apply` once. It uses TLS, transfers public application relations to the migration role, assigns the job database to a separate login and removes default database access. The two databases commit separately. On any failure keep traffic closed and inspect both databases before recovery. Never retry a partial transfer blindly.
5. Finish the reviewed Terraform change, roll the Inngest service onto its job-only URI, and check the active task definition. Verify that no old tasks rely on the old database password or URI. Drain old tasks before retiring their parameters. Verify the API task uses `lulia_runtime` and the migration task uses `lulia_migrate`. The deploy tool checks the roles and references before release. The API verifies its actual database permissions at startup and readiness.
6. Use the authorized main Deploy workflow to snapshot, migrate through `0078_google_handoff` or later and release the exact reviewed images. During maintenance allow the release probes and synthetic account only. Follow all [repair and recovery steps](PRIVATE_FILE_CUTOVER.md) with a separate authorized maintenance task and recovery key. The repair tool needs access to private storage that the migration task intentionally lacks. Keep old links revoked. Verify the counts and review the quarantined work before opening traffic.
7. Confirm the signed-in smoke, session revocation, closed purchases, protected original links, intended student activity links and public catalog resources. Verify the released SHA, IAM references and database principals. Existing tabs require a new sign-in. Pending Google consent and jobs missing ownership data must restart under the correct account. After the rollback window, rotate the old master credential and retire any remaining obsolete references.

On failure keep traffic closed even if the orchestrator restores a previous image. Use a build compatible with private storage and row policies. Restore the pre-cutover snapshot in isolation if ownership repair is needed. Never reopen an earlier public bucket or restore broad database access to resume service. Compare and reconcile changes before bringing writers back.

## The release flow

Pull request → automatic tests → merge → press **Deploy** in GitHub → build → database snapshot → database update → gradual rollout → automatic test → automatic rollback if it fails.

- **Tests** (`.github/workflows/ci.yml`): the API suite on a clean database, the dashboard build, Terraform checks, the file gate's test and a secret scan.
- **Deploy** (`.github/workflows/deploy.yml`) starts only by hand, only from `main`, only for a commit whose tests passed. GitHub signs in to AWS with a short-lived role, so no AWS keys are stored there.
- **`infra/scripts/deploy.py`** snapshots the database (keeping the last five pre-deploy snapshots), runs migrations as a one-off task, rolls out the API and then the website, and runs `infra/scripts/smoke.py`. If anything after the migration fails, the services return to the previous version. A database change is not undone automatically; the snapshot named in the failure message is the way back.

### Two releases for the nationwide launch

Both pull requests can be on main before production changes. The manual **Deploy** workflow runs only from main and accepts two choices. It always uses the release controls from that main commit. It checks the latest main push CI for the controls and for the selected application commit before obtaining AWS credentials and again before rollout. The API, dashboard and migration image use the selected source and its full commit ID. Every rollout still requires a separate authorization from Brian.

1. **Nationwide standards** — After approval, dispatch from main with `release_target=standards-230` and **prepare only** off. This selects only [the PR 230 main merge](https://github.com/bzinkan/Lulia/commit/64758d257a5208de3bfe7c964d1cec98205e5405). Both services must be stable on the preceding main images at `c90bbfeb38cac81a5e39e020bff950edefa9d52c`. The option cannot release a branch, a supplied SHA or an older image over Lesson Lab. Confirm the snapshot, migration, rollout, smoke tests and API and dashboard tags.
2. **Public catalog** — Stop for the separately authorized [nationwide load](STANDARDS_LOAD.md). Verify the production baseline, backup, storage and bundle digest first. Use the rehearsed bundle, preserve Ohio and leave unapproved replacement editions inactive. Compare the post-load scoreboard and Ohio records. Brian runs the [first live checklist](SOLO_LAUNCH_CHECKLIST.md) and records any issues. A successful workflow does not attest to this manual check.
3. **Lesson Lab** — After Brian clears the first release and authorizes the second, dispatch from main with `release_target=main` and **prepare only** off. Check the exact selected main SHA and its push CI. Mixed images, an unfinished rollout or an attempt to jump directly from the old production images stops the release. Confirm the new versions, purchases off and smoke tests, then run both checklists. Remove the one-time standards choice in a later cleanup once the rollback window closes.

The first application still uses the legacy model setting names. The main release controls route assignment writing to Astra 6.2 and checking to Sol 6.2 through OpenAI, and strip the retired provider key from newly registered API tasks. The second application uses its [OpenAI role settings](OPENAI_USAGE_AND_REVIEW.md). The release script sets `OPENAI_PLANNING_MODEL` to `gpt-6.3-astra` and removes any inherited curriculum override when cloning the API task definition. Check the registered task for this setting before testing a lesson plan. Verify production access, grant funding and account cost controls before generating materials. The owner estimate does not cap spending.

Keep `keep_legacy_api_rollback_access=true` during the transition. The old API task definition may need its existing Parameter Store reference to restart after a failure. This flag preserves the execution role’s startup permission only. New API tasks do not receive the retired key. After checking active and rollback revisions no longer reference the old parameter, use a separately reviewed Terraform change through the wrapper to set the flag to false. Do not delete the old parameter or alter the running task during preparation.

If either check fails, stop before the next release. Investigate the recorded CI result or service versions. Never force the standards target over a different image. Use the normal snapshot and rollback procedures for a failed rollout.

## Job log privacy

Use [Inngest's LOG_LEVEL setting](https://www.inngest.com/docs/self-hosting) at WARN for the production job runner. INFO can log complete event payloads, including private assignment data. The API uses a separate logging configuration.

The application deployment does not replace the running job definition. For this configuration change, use the Terraform wrapper to review the job definition change, drain active work, roll the Inngest service onto the reviewed revision and verify the running task's LOG_LEVEL. Confirm job registration and delivery with a synthetic assignment. Check new log entries for work-order fields using aggregate counts only. Keep historical evidence under its existing access and retention controls.

## What runs

| Part | On AWS | Size |
|---|---|---|
| API (FastAPI with Chromium) | ECS Fargate | 1 vCPU, 3 GB |
| Website (Next.js) | ECS Fargate | 0.25 vCPU, 0.5 GB |
| Job runner (Inngest) | ECS Fargate, reached only inside Lulia's network. It learns the API's jobs only when it starts, so each release sends them (`deploy.tell_job_runner`) | 0.5 vCPU, 1 GB |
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

## Password sign-in and reset emails (Phase 65, SendGrid since Phase 67)

Teachers can sign in with Google or with an email and password. Forgotten passwords are reset by a link sent from `noreply@lulialessonlab.com` through SendGrid. Terraform sets `PASSWORD_SIGNIN_ENABLED`, `EMAIL_BACKEND=sendgrid` and `EMAIL_FROM` on the API (`var.password_signin`, default on) and stores `SENDGRID_API_KEY`; the API will not start with password sign-in on and no real key. The Super Admin console stays Google-only.

What is in place (2026-11-24):

1. SendGrid domain authentication for `lulialessonlab.com` (the SendGrid account SchoolPilot also uses), verified. Its three CNAME records are in `infra/terraform/email.tf`. The domain's SPF `-all` and strict DMARC stay; SendGrid's DKIM signature for the domain passes DMARC.
2. A restricted SendGrid API key, "Lulia password reset", with only Mail Send. To replace it: create a new one the same way, copy it when SendGrid shows it, run `.\infra\scripts\set_sendgrid_key.ps1`, then Deploy.
3. Test on the live site: create a password account, sign out, use "Forgot password?", and follow the email.

To turn password sign-in off again, set `password_signin = false` in `terraform.tfvars`, plan, apply and Deploy. Existing passwords stay stored and work again when it is turned back on.

An SES production-access request was sent on 2026-11-24 before the switch to SendGrid; nothing uses SES.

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

For the existing Ohio site, use the [national public standards migration](STANDARDS_LOAD.md). The version 2 bundle preserves reviewed row IDs and leaves Ohio's selections and taught marks intact. The steps below describe the older bootstrap bundle for a new database. A national production load needs Brian's separate authorization.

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
