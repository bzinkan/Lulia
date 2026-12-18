# Public standards review

The audit covers 50 states and DC, kindergarten through grade 12, and Math, ELA, Science and Social Studies. Its 2,652 cells are an inventory of possible combinations. Each one requires its own evidence. An imported catalog alone carries an unverified label. The review file starts empty.

## Inspect the catalog

Run from the repository root in the API environment. The first two commands use the configured database in a read-only transaction. The third accepts a JSON array with the same public columns selected by `scripts.audit_standards.catalog_rows`.

```sh
python -m scripts.audit_standards --database --summary
python -m scripts.audit_standards --database --require-verified
python -m scripts.audit_standards --fixture public-rows.json --summary
```

The strict check exits with status 1 while any cell lacks state verification. The full report lists available counts, conflicting codes, framework IDs and missing embeddings. Other subjects and unassigned grades appear separately. National fallback never counts as state verification. Keep custom teacher uploads out of the input. The application labels those materials as custom.

## Stage one state for review

Use a dedicated staging database with current migrations. Importing accesses the Common Standards Project and writes a new, inactive state edition. The embedding command uses the configured paid model service and writes vectors. Run those jobs only for an authorized batch.

```sh
python -m scripts.import_standards --state OH --edition candidate-1
python -m scripts.audit_standards --database --candidate FRAMEWORK_UUID
python -m scripts.embed_standards_parallel --candidate FRAMEWORK_UUID
```

Use the framework UUID emitted by the importer. A repeated title, missing source set, ambiguous jurisdiction or partial row count stops the import. A candidate is an intermediary copy. Find the applicable edition at the state education agency and compare its effective year, subjects, grade ranges, courses, codes, exclusions and wording against the cleaned catalog. Resolve missing or duplicated standards in a new staged edition. Preserve every earlier ID and teacher selection.

## Record the evidence

1. Prepare a review JSON object keyed by jurisdiction, grade and subject, for example `OH/4/Math`. Each value needs the official HTTPS `source_url`, `edition`, `reviewer` and ISO date `reviewed_at`.
2. Run `python -m scripts.audit_standards --database --candidate FRAMEWORK_UUID --reviews draft.json`. After the reviewer confirms the exact catalog, copy its cell digest into the corresponding record as `digest`. Rerun the audit. The digest binds the edition, URL, catalog IDs, grade, subject, codes and descriptions. A matching digest cannot establish the authority or completeness of the source on its own.
3. Review the resulting additions to `src/lms_agents/config/standards_reviews.json` through the normal code review process. Keep records for unrelated jurisdictions intact. The digest includes database identities, so independently reimported UUIDs require separate verification. Restart the app when the installed review file changes.

## First activation only

Run `python -m scripts.activate_reviewed_standards --candidate FRAMEWORK_UUID` for a read-only eligibility check. It requires at least one loaded core cell, verified evidence on every loaded cell and embeddings on its cleaned standards. It rejects unreviewed course labels and any existing active edition in that state. Review empty cells against the intended scope separately. The operator may add `--apply` for an authorized first activation. That operation locks both tables, rechecks eligibility and activates one framework in a single transaction.

Courses, electives and replacements need a separate reviewed migration that preserves prior selections. After an approved activation, rerun the inventory and check the teacher picker against the reviewed state, grade and subject. Check that prior work, unrelated states and teacher uploads remain unchanged.
