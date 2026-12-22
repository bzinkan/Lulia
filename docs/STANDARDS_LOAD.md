# National public standards load

**Preparation only.** This is a separate operation from deploying the application. The December 21, 2026 rehearsal used isolated local databases and the public portions of a local development snapshot. It did not read or update production. No agency batch was approved, published or imported into a production database.

## What the bundle contains

`python scripts/prod_seed.py export --states all --out <new-directory>` selects the **public standards** profile, version 2. Use an already migrated staging database and a new empty directory on approved storage. The exported tables are `standards_frameworks` and `standards` only. The default is all 50 states, DC and active national fallback material. Each state needs one active public copy. Teacher uploads, inactive historical versions, books, flags, classes, grades and assignments are excluded. The old limited-state bootstrap profile still exists for initializing a new site. Select `--standards-only` for a subset of jurisdictions without any bootstrap side effects.

The archived set contains existing active imports, not completed agency reviews. Keep their unchecked, disputed and fallback labels. A place in this bundle does not establish local coverage for a particular course. Run the launch scoreboard on the imported database.

### Rehearsal measurements

The source copy was read-only. The target started with the Ohio and national portion, a fictional Ohio assignment, one saved row reference, and a taught mark. Both used PostgreSQL 16 with UTF-8 and pgvector 0.8. Retain the exact three-file bundle used for review and verify its manifest fingerprint independently before transporting it.

| Measurement | Observed |
|---|---:|
| Compressed data files and manifest | 4,708,444,690 bytes |
| Existing public records in the staging baseline | 62,102 |
| New frameworks and records inserted | 50 and 1,148,692 |
| Final jurisdictions and frameworks, including national | 51 and 52 |
| Records with embeddings | 1,210,794 of 1,210,794 |
| Ohio record IDs kept | 58,514 |
| Final staging catalog, including ordinary indexes | 7,160,430,592 bytes |
| Peak PostgreSQL data directory sampled during import | 15,112,679,424 bytes |
| Source catalog including the HNSW vector index | 16,025,460,736 bytes |
| HNSW index alone on the source | 8,363,278,336 bytes |

Manifest SHA-256 for this rehearsal only

```text
9128d60f293f69e06a76789bfc60ee615eb1b26f8804fbb7ef5e6622f850b0aa
```

The staging database used the project initialization schema with both vector columns. It did not contain a production HNSW index. The release loader preserves any existing indexes. Live index maintenance can materially change load time, temporary usage and write-ahead logging. Use **32 GiB of free database storage above the existing baseline** as a planning estimate, allowing roughly 14 GiB for incoming plus temporary data, 8 GiB for the vector index and 10 GiB for WAL and growth. Check actual free space, WAL retention, index size and replication lag before the release. Allow more capacity if the target requires it. Reserve at least **6 GiB of free task storage** for this bundle separately. Recalculate for a different bundle. These estimates are not a capacity check on the live system.

## Staging and Ohio

Use `python scripts/prod_seed.py load --dir <bundle-directory>` against a dedicated staging copy. It requires the same PostgreSQL major, encoding, vector release series and compatible vector dimensions. The loader validates the manifest and checksums, copies into temporary tables and checks UUID collisions, public ownership, framework boundaries and parent links before an atomic insert. It does not run the general bootstrap, rebuild indexes, seed activities or activate an inactive edition. The final transaction blocks concurrent standards writes. Schedule a maintenance window and monitor the import. Failures before commit roll back the catalog.

**Ohio is already active.** The base migration pairs the incoming Ohio tree with the site's current active tree. It matches parents, codes, grades, subjects, descriptions and organizing fields, preferring existing UUIDs. Identical parent labels can hide different children. Match from the leaves up, retaining common IDs in each subtree. Pair remaining duplicates by UUID only if the parent fields and complete child trees are interchangeable. Reject disconnected or cyclic records. The frozen Ohio tree had 256 sibling groups with matching fields and different descendants. The comparison preserved 58,514 identities in the target under unchanged, reversed, partially replaced and fully replaced UUIDs. With an exact match, the loader keeps every original row in place, even if the source used different UUIDs. It discards the redundant incoming copy from temporary storage only. Different semantics, missing nodes, an unrelated ID collision or multiple active Ohio frameworks stop the load. Investigate those differences before proceeding. Do not delete old data, re-import a replacement from files or treat Ohio as a first activation.

The rehearsal compared the saved Ohio row and its active framework, the fictional assignment's stored code, and the taught code, teacher and timestamp before and after. Reloading the full 51-jurisdiction bundle inserted zero frameworks and zero standards, and the same Ohio checks passed again. An isolated database regression also changed the Ohio UUIDs, rejected an incorrect description, verified that retry inserted no duplicates, and checked that an explicitly transported agency edition retained its exact IDs and vectors and remained inactive.

## Including an agency edition later

Use a **separate staging copy** with the public imports already loaded. Keep the original agency documents outside source control. Point `AGENCY_FILES` to the directory of agency publications named by [the reference index](../src/lms_agents/tools/standards_sources.py) and `NEW_BUNDLE` to a new empty destination. On the original Windows workstation, the rehearsal files are under the designated D: project directory. For example, these PowerShell commands demonstrate a jurisdiction whose source files have been collected.

```powershell
$state = "NJ"
python -m scripts.stage_standards_editions $env:AGENCY_FILES --state $state
if ($LASTEXITCODE) { throw "Agency file validation failed" }
$batch = python -m scripts.stage_standards_editions $env:AGENCY_FILES --state $state --stage-inactive
if ($LASTEXITCODE) { throw "Staging failed" }
$candidate = ($batch | ConvertFrom-Json).candidate
python -m scripts.spot_check_standards $env:AGENCY_FILES --state $state --candidate $candidate
```

Use an existing staged candidate UUID in place of staging it twice. The final command produces a pending review only. Follow the [agency review process](STANDARDS_REVIEW.md) for the sampled lists, pending holds and embedding requirement. Embeddings are separately funded and were not generated in this rehearsal. **Keep the candidate inactive.** When ready, export it together with the imported public baseline.

```powershell
python scripts/prod_seed.py export --states all --candidate $candidate --out $env:NEW_BUNDLE
```

Repeat `--candidate` for additional explicitly chosen inactive IDs. Test that new bundle on a second dedicated staging copy. Use `python -m scripts.audit_standards --database --candidate <UUID>` and compare the record and list digests with the reviewed staging rows. Read back class references, taught marks, the state scoreboard and every removed code. Never stage again in production. To replace an existing imported copy, follow the [state list switch](STANDARDS_SWITCH.md). Transfer the bundle first. After a switch, neither seed profile may flatten that state or reload the baseline over it.

## Release boundary

Stop here until Brian authorizes the production load through the [AWS release runbook](AWS_DEPLOYMENT_PLAN.md#loading-the-shared-data). Verify the exact passing main commit and image, backup snapshot, storage, bundle fingerprint and rollback procedure first. Transfer only the rehearsed bundle through the approved private seed path. If the production baseline differs, stop, rehearse against the new baseline and investigate the mismatch. After a separately authorized load, compare the public inventory, Ohio history and teacher-facing availability with staging. A completed database load does not constitute review or permission to activate candidate editions.
