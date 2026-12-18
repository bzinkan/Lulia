# Public standards review

The audit covers 50 states and DC, kindergarten through grade 12, and Math, ELA, Science and Social Studies. Its 2,652 cells are an inventory of possible combinations. Each one requires its own evidence. An imported catalog alone carries an unverified label. The review file starts empty.

## Compare official publications

The index covers **166 of 2,652** jurisdiction, grade and subject combinations across six states. The 15 reference publications contain 4,384 codes counted once per publication. Of these, 1,306 come from the four Florida and Ohio references below. Ohio high school ELA uses two grade bands. A code shared by grades 9 and 10 counts once in the publication and appears in each grade comparison. A fifth publication covers the upcoming Ohio K–8 ELA edition separately. No classroom catalog has been approved by adding these references.

| Save the publication under this name | Publisher PDF | Scope | PDF pages | Distinct codes |
| --- | --- | --- | --- | ---: |
| `oh-math-2017.pdf` | [Ohio mathematics, 2017](https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/Mathematics/Ohio-s-Learning-Standards-in-Mathematics/MATH-Standards-2017.pdf.aspx?lang=en-US) | K–8 | 10–55 | 228 |
| `oh-ela-2017.pdf` | [Ohio ELA, 2017](https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards/ELA-Learning-Standards-2017.pdf.aspx?lang=en-US) | K–12 | 15–62 | 455 |
| `fl-math-best.pdf` | [Florida B.E.S.T. mathematics, adopted 2020](https://cpalmsmediaprod.blob.core.windows.net/uploads/docs/standards/best/ma/mathbeststandardsfinal.pdf) | K–8 | 18–100 | 298 |
| `fl-ela-best.pdf` | [Florida B.E.S.T. English language arts](https://cdn.fldoe.org/core/fileparse.php/7539/urlt/elabeststandardsfinal.pdf) | K–12 | 27–142 | 325 |
| `oh-ela-2026.pdf` | [Ohio revised ELA, 2026](https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards/2026-Revised-ELA-Standards-K-12.pdf.aspx?lang=en-US) | Upcoming K–8 | 6–71 | 402 |

Use the publications listed above. [Ohio’s mathematics page](https://education.ohio.gov/Topics/Learning-in-Ohio/Mathematics/Ohio-s-Learning-Standards-in-Mathematics) also offers a companion workbook. Its standard column omitted `7.SP.4` when checked. The adopted PDF includes it on PDF page 50. [Ohio’s ELA guidance](https://education.ohio.gov/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards) identifies 2026–27 as the transition year and 2027–28 as the first year of revised K–8 instruction. The link labeled 2017 Excel returned the 2026 workbook during this check. Grades 9–12 retain the 2017 standards. [Florida’s mathematics page](https://www.fldoe.org/academics/standards/subject-areas/math-science/mathematics/) links to the department’s publication on CPALMS.

### Grade and wording references

| Save as | State source and snapshot | Grades | Distinct identifiers |
| --- | --- | --- | ---: |
| `ca-math.csv` | [California mathematics, 2013](https://www2.cde.ca.gov/cacs/math?dl=1) | K–8 | 289 |
| `ca-ela.csv` | [California ELA, 2013](https://www2.cde.ca.gov/cacs/ela?dl=1) | K–12 | 457 |
| `ca-history.csv` | [California history and social science, 1998](https://www2.cde.ca.gov/cacs/history?dl=1) | K–8, 10–12 | 618 |
| `ca-science.csv` | [California NGSS, 2013](https://www2.cde.ca.gov/cacs/science?dl=1) | K–12 | 208 |
| `ga-math.json` | [Georgia mathematics, CASE 2024-10-09](https://case.georgiastandards.org/ims/case/v1p0/CFPackages/e9dd7229-3558-4df2-85c6-57b8938f6180) | K–8 | 67 |
| `ga-science.json` | [Georgia science, CASE 2025-05-29](https://case.georgiastandards.org/ims/case/v1p0/CFPackages/27a08dc6-416e-11e7-ba71-02bd89fdd987) | K–8 | 53 |
| `ga-social.json` | [Georgia social studies, CASE 2026-08-04](https://case.georgiastandards.org/ims/case/v1p0/CFPackages/a446e74c-463e-11e7-94f5-b49cee8b2d8c) | K–8 | 158 |
| `ga-ela.json` | [Georgia ELA, CASE 2026-07-09](https://case.georgiastandards.org/ims/case/v1p0/CFPackages/391c3abe-c1ec-4a4a-a942-c9e152b35102) | K–12 | 415 |
| `nj-ela-2023.docx` | [New Jersey ELA, 2023](https://www.nj.gov/education/standards/ela/Docs/2023_NJSLS_ELA.docx) | K–12 | 376 |
| `nj-science-2026.docx` | [New Jersey science, 2026](https://www.nj.gov/education/standards/science/Docs/2026_NJSLS_Science.docx) | K–12 | 208 |
| `or-math-2021.pdf` | [Oregon mathematics, 2021.31](https://www.oregon.gov/ode/educator-resources/standards/mathematics/Documents/2021%20Oregon%20Math%20Standards_new%20template%20version.pdf) | K–8 | 229 |

The 11 structured references cover **122** combinations and **3,078** publication codes. Each statement is compared by its code and grade with a SHA-256 fingerprint of the source wording. Unicode NFC and repeated whitespace are normalized. Case, punctuation and mathematical symbols in the wording are preserved. Only identifiers, hashes and source metadata are stored in `src/lms_agents/config/standards_editions.json`. Review content permissions before any redistribution. The import preview reads source statements in memory and never saves their text to the application.

- [California](https://www.cde.ca.gov/BE/st/ss/) publishes CSV results in its content standards browser. Match the exact grade range, omit course pathways and ELA cross-disciplinary literacy strands, and skip codes marked inapplicable or reserved for later grades. History includes separately identified substandards and both grade 12 courses. Grade 9 has no history rows. For science, compare the performance expectation paragraph.
- [Georgia](https://case.georgiastandards.org/) supplies adopted CASE packages. Dates above identify document snapshots by last change, not implementation years. The parser walks each item's ancestry to a specific general course and checks the stated grade. It uses standard-level items, omits separate skills, practice headings and accelerated course copies, and never infers high school grade assignments from course names. These packages specify CC BY-NC-SA. Keep the comparison separate from reuse or publication of the prose.
- [New Jersey ELA](https://www.nj.gov/education/standards/ela/2023/index.shtml) compares the numbered main statements. Separate paragraphs containing subparts still need review. [The science adoption memo](https://nj.gov/education/broadcasts/2026/jun/3/AdoptionoftheNewJerseyStudentLearningStandardsforScience.pdf) identifies 208 performance expectations for 2026–27. Check the four changes at `K-ESS3-3`, `K-2-ETS1-1`, `3-ESS3-1` and `HS-ESS3-2`. Grade-band membership does not mean each expectation must be taught in every year of a band.
- [Oregon](https://www.oregon.gov/ode/educator-resources/standards/mathematics/Pages/default.aspx) lists both the adopted PDF and an Excel companion. The workbook’s “K12 text only” sheet agrees on the 229 K–8 codes. The wording of `1.NBT.C.4` and `6.GM.A.3` differs. The comparison uses the adopted PDF.

### Reproduce the source check

Place local copies of the 16 public documents in a single directory outside the checkout. Run the following commands in the API environment, substituting the directory available there. The first three commands read only local files. They make no downloads, paid model calls, or database connections.

```sh
python -m scripts.check_standards_sources /path/to/publications
python -m scripts.check_standards_sources /path/to/publications --only oh-ela-2026
python -m scripts.preview_standards_editions /path/to/publications
python -m scripts.audit_standards --database --publications --summary
python -m scripts.audit_standards --database --publications --candidate FRAMEWORK_UUID
```

The checker validates the SHA-256 of each entire file before parsing it and compares the exact code sets against `tools/standards_sources.py`. For structured editions it checks every grade and wording hash. A repeated code within a grade stops the structured check. The preview also accepts `--only` with a publication ID such as `or-math-2021`. It keeps bands together, sends the in-memory rows through the same cleaning and inventory code as a proposed catalog, and fails if any identifier, wording or grade is lost or changed. Results include grade counts and source digests. Every preview remains unverified. A changed document requires a new review. Page numbers count the cover. Ohio’s numbered exclusions for later grades and inapplicable literature standards are excluded. Spacing in Ohio’s printed identifiers is normalized, including `RI.8 10` on PDF page 26 of the 2017 ELA document. High school mathematics courses, shared practices, interventions, alternate standards and any subparts beyond the indexed scope require separate review.

### Interpret the result

The publication report shows missing and unexpected codes for the full, cleaned state list. For structured references, it also lists codes with different wording. The summary counts full code matches, full wording matches and verified catalogs separately. A missing state catalog or national fallback contributes zero state matches. A code may differ because of spelling, placement, or an older edition. Check the primary source before changing it. The full nationwide audit remains available without `--publications`. The strict flag always evaluates all 2,652 cells.

Curriculum and the state grade browser compare the whole list before filtering or pagination. Teachers can expand the differences and open the state publication. The picker withholds conflicting codes from new choices. Existing saved materials and course selections remain intact. A grade comparison does not apply to a teacher’s custom list or selected course subset.

For indexed cells the review receipt must use the exact edition and agency file URL in `PUBLICATIONS` and the code list must match in both directions. Each indexed receipt also binds the exact agency file fingerprint, so a replacement at the same address needs a new review. Where source statements are indexed, any wording discrepancy blocks verification even with a new review receipt. Automated matches always leave the human review pending. Changing the Ohio ELA reference requires a reviewed change to `REFERENCE` and new receipts. No passage of time changes the selected edition.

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
