# Private files and Community copies

Run this procedure only during an authorized release. A normal service rollout alone leaves historical records and cached links unchanged.

## Prepare

1. Rehearse with fictitious data on a restored schema. Keep the runtime database role separate from the maintenance role. The repair uses the standard database connection settings. It sets PostgreSQL row security to off so PostgreSQL refuses a filtered view. Use a maintenance account that can see the complete tables.
2. Apply the schema through `0077_community_worksheets` to the rehearsal copy. Run `python -m scripts.repair_private_materials` from the release image. This inventory reads database records and prints only counts. Review the counts and ensure enough space for recovery objects. If the counts are surprising, review the ownership history before proceeding.
3. Provision an independent Fernet recovery key in the operator's secret store. Make it available only to the repair task through `LULIA_RECOVERY_KEY`. Verify the retained key is retrievable from the recovery environment. Keep it out of app tasks, arguments and logs.

## Cut over

1. Pause writes and old workers, restrict public traffic and take a verified database snapshot. Keep object versioning on. Follow [the AWS release procedure](AWS_DEPLOYMENT_PLAN.md), including the exact main commit checks and the Terraform wrapper.
2. Deploy the restricted bucket policies and files function. Wait for the distribution change and invalidate all old files-distribution cache entries, including alternate paths that may have been cached after rewriting. Wait for invalidation to finish. Preserve the student activity prefix, vetted decks, hotspots, public-domain videos and shelf worksheets. The former image, upload, lesson-plan and teacher video paths must be inaccessible. Verify with synthetic controls. Existing S3 pre-signed grants issued before cutover bypass CloudFront until they expire. Restrict access to old grants or wait out their maximum lifetime before claiming revocation. A revoked URL cannot recall a file already downloaded.
3. Install the migrations through `0077_community_worksheets` and the new code while traffic remains restricted. Re-run the inventory, then run `python -m scripts.repair_private_materials --apply` with the same settings. The job fails if it cannot lock the tables or verify encrypted backups. It commits all database changes together. Recovery objects are written under `lulia-generated/quarantine/v1/` and never exposed through the files site. A failed attempt can leave encrypted backups in place.
4. Run the inventory again. Expect no pending repairs. Reopen only after owner reads work, an unrelated teacher and a signed-out browser cannot use the same link, and an earlier session cannot use the new one. Verify a private video seek, student printable, name crop, image and plan, and an intentionally public student activity. In full mode, check Community preview and adoption before and after unsharing.

## Regenerate student editions

The migration stops other teachers from reading any row in `assignments`, including rows previously marked public. It creates an empty `community_worksheets` table. The offline repair reconstructs missing editions under the `publish_student` action using approved student content, labeled grade and subject, and public standard codes. It never copies original files, rendered HTML or an answer key. Re-running the repair does not overwrite an existing edition.

To regenerate a particular edition after cutover, the owner unshares it, checks the student preview, and shares it again in full mode. This creates a new edition after the rights and moderation checks. Verify the updated preview using a separate synthetic teacher before relying on it. Previously adopted copies remain independent. In launch mode, leave sharing disabled.

## Review and recovery

- Review `private_review` snapshots before republishing ambiguous items. The owner's original stays private. Later owner edits remain private until explicitly republished.

- A verified original remains at its existing private object key. The API issues fresh session-bound links. Stored plan links are cleared and the next export renders the PDF again. Raw uploaded files stay private.
- A repaired copy keeps the recipient's student text and local class. A separate snapshot preserves the full pre-repair version. A local correction that cannot be distinguished from a previous author correction is held for review. Review items marked `work_order.corrections_for_review` and rows marked `work_order.quarantined`. Missing parents, unsupported renderings, unverified source rights and ambiguous original ownership require review. Preserve linked submissions, grades and teacher changes.
- Authorized recovery staff can find a record by table and row ID in the private backup prefix. Decrypt in a restricted recovery environment, verify the authenticated Fernet payload and compare the plaintext SHA-256 with the digest in the object name. Check the embedded table, record and action against the snapshot before recovering verified recipient edits. Restore into an isolated database first. Never place inherited keys or teacher notes in a recipient's row.
- If any rollout stage fails, keep the private storage policy and traffic restriction in effect. Service rollback does not revert the database or restore access controls. Correct the release or restore a snapshot into an isolated environment, repeat the repair and verify before switching traffic. Keep backups under the organization's protected-data retention schedule.
