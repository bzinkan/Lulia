# Switching an imported state to reviewed standards

Brian can launch with labeled imports. His [spot checks](STANDARDS_SPOT_CHECKS.md) are optional. A saved review does not install a list or authorize a production load. The following steps are for an operator in a staging copy.

## Rehearse one state

1. Apply the additive migration `0084_state_list_switch` and restore the [pre-switch release bundle](STANDARDS_LOAD.md). Retain an independent backup. Use the current framework ID from the target, particularly for Ohio. Use the inactive candidate ID from the exact rows Brian reviewed.
2. Record the grade lists, prior selections, worksheet references and taught marks. Include a grade outside the replacement scope and a shared course. Keep private class data out of reports.
3. Check every candidate embedding and confirm the installed review file matches the candidate. Preview without writing.

~~~sh
python -m scripts.audit_standards --database --candidate REVIEWED_UUID
python -m scripts.activate_reviewed_standards --candidate REVIEWED_UUID --replace IMPORTED_UUID
~~~

4. By default the check requires evidence for every loaded list. If a passing batch has separate unresolved lists, add **--keep-unreviewed** to retain their imported placements. A failed or incomplete sample blocks the whole state. A missing vector, changed row, wrong state, private upload, duplicate active framework or unsupported course label stops the switch.
5. For an authorized staging rehearsal only, repeat the exact approved command with **--apply**. The transaction takes write locks with a five-second acquisition limit, checks the records again and commits the changes together. A failure rolls the transaction back.
6. Rerun the public inventory and launch scoreboard, then compare each affected picker and code lookup. Check approved labels, unchecked imports, other grades in shared bands, unrelated subjects, saved course checkboxes, existing worksheet snapshots and the original dates on taught marks. Keep this rehearsal separate from production.

## Preservation and recovery

Only the replacement framework is active. The original framework points to its active successor in the same state. New work uses the replacement for each released grade and subject. Imported placements remain readable elsewhere. A grade 6–8 standard can remain available in grades 6 and 8 when grade 7 switches. An unresolved candidate entry has no visible placement. Prior Studio selections stay available by their saved IDs until removed. The switch never rewrites teacher data, standard text, grade labels or parent links. Taught marks keep their original class, code and date. No mark transfers to a differently spelled code.

The switch handles one initial import and one reviewed successor. A subsequent edition requires a new migration plan. Neither seed profile carries switch history. For a failed rehearsal discard the staging copy and restore the preserved pre-switch backup. A production restore requires its own authorization and reconciliation of newer teacher activity. Never rerun the importer, reset saved IDs or delete either framework.

Stop before production. Follow the [AWS runbook](AWS_DEPLOYMENT_PLAN.md#loading-the-shared-data) only with Brian’s release authorization.
