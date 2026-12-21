# Nationwide standards launch review

December 21, 2026 · 50 states and DC · staging only

**Launch is pending.** Opening an imported list does not imply anyone checked it. The imported catalog rehearsal and the agency-file rehearsal are different measurements. This is a frozen development snapshot, not an inventory of production.

## Collection

Of 2,652 grade and subject lists, **1,505** have agency files and reproducible readers. **210** have an [agency link and specific explanation](../src/lms_agents/config/standards_exceptions/) for why the state does not issue a separate list for that grade. **937** still need research, including 294 in high school. The 184 references have 40,069 distinct codes counted per reference and 61,662 grade placements. Rebuilding all 48 represented jurisdictions and reading back the database rows produced 30 batches eligible for a complete sample. The staging exercise rolled back those candidate writes. Do not use their temporary IDs for a release.

| New agency reader | Lists added | Indexed to date |
|---|---:|---:|
| Prior index | — | 1,342 |
| Illinois social studies | 13 | 1,355 |
| Wyoming ELA | 13 | 1,368 |
| Vermont social studies | 13 | 1,381 |
| Delaware social studies | 13 | 1,394 |
| Illinois ELA, mathematics and science | 30 | 1,424 |
| Wisconsin social studies | 13 | 1,437 |
| Pennsylvania ELA and mathematics | 22 | 1,459 |
| Wyoming social studies | 13 | 1,472 |
| New York science | 4 | 1,476 |
| Massachusetts social studies | 9 | 1,485 |
| North Carolina mathematics and science | 18 | 1,503 |
| Pennsylvania social studies | 2 | 1,505 |

Alaska returned rejection pages. Arizona and Virginia denied file retrieval. Stop collection for those jurisdictions pending usable agency files. Further retrievals were blocked for Kentucky ELA, Michigan math, ELA and social studies and New Hampshire social studies. Florida science needs the applicable new publication. Oregon kindergarten social studies has conflicting text under K.G.GR.2. See the [collection notes](standards/). No access failure counts as an exception. An exception for a course does not verify a classroom's course assignment.

## What teachers can use

The [staging load](STANDARDS_LOAD.md) kept public IDs, embeddings and Ohio's already active catalog. It did not activate replacement editions. All 2,516 imported state lists show without a checked claim. Of those, 1,161 have ambiguity. The remaining 136 positions have 66 national fallback lists and 70 with no selectable list. Of these 136, teachers can browse published state code references in 88 and see agency guidance in 48. Reference codes are read-only. The guidance does not turn an unavailable list into a usable one.

The picker was exercised offline against all 2,652 groups from the same staging export. After removing held codes from new selections and including the national tier for missing lists, all 253,830 selectable code placements and all 2,652 coverage labels matched this report. That replay supplied staged rows to the real query function. A separate authenticated Create test checked selection and preservation of an exact national ID against PostgreSQL. A search with zero hits and a fully disputed state list must never substitute a national selection.

The table counts grade placements, so a code available for three grades counts three times. A list is thin here if it has fewer than five usable state codes. This reporting threshold does not change eligibility. Forty-one state lists qualify, including one with no usable codes in grade 2 science in Utah. In addition to conflicts, 48 code placements have other source holds. No spot checks or per-list approvals have been recorded. Review [the evidence rules](STANDARDS_REVIEW.md#record-the-evidence) on durable candidate rows before activating anything.

| State | Spot-checked | Unchecked | National | No list | Usable state codes | National codes | Conflict holds | Thin | Indexed | Exceptions | Open | Dropped | Added |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Alaska | 0 | 36 | 13 | 3 | 3,041 | 537 | 37 | 0 | 0 | 4 | 48 | 2,377 | 0 |
| Alabama | 0 | 52 | 0 | 0 | 8,218 | 0 | 555 | 0 | 34 | 8 | 10 | 784 | 0 |
| Arkansas | 0 | 52 | 0 | 0 | 15,481 | 0 | 753 | 0 | 22 | 12 | 18 | 2,014 | 0 |
| Arizona | 0 | 52 | 0 | 0 | 4,294 | 0 | 252 | 1 | 0 | 4 | 48 | 533 | 0 |
| California | 0 | 39 | 0 | 13 | 2,612 | 0 | 194 | 0 | 47 | 5 | 0 | 869 | 0 |
| Colorado | 0 | 39 | 13 | 0 | 899 | 537 | 445 | 2 | 48 | 0 | 4 | 445 | 0 |
| Connecticut | 0 | 48 | 0 | 4 | 2,936 | 0 | 117 | 8 | 22 | 4 | 26 | 182 | 35 |
| the District of Columbia | 0 | 52 | 0 | 0 | 4,095 | 0 | 62 | 0 | 22 | 4 | 26 | 224 | 67 |
| Delaware | 0 | 48 | 0 | 4 | 2,111 | 0 | 18 | 0 | 26 | 0 | 26 | 195 | 0 |
| Florida | 0 | 52 | 0 | 0 | 19,001 | 0 | 73 | 0 | 22 | 0 | 30 | 221 | 0 |
| Georgia | 0 | 52 | 0 | 0 | 5,862 | 0 | 513 | 0 | 52 | 0 | 0 | 1,491 | 377 |
| Hawaii | 0 | 52 | 0 | 0 | 3,827 | 0 | 13 | 0 | 13 | 0 | 39 | 13 | 0 |
| Iowa | 0 | 52 | 0 | 0 | 4,069 | 0 | 169 | 0 | 44 | 4 | 4 | 945 | 148 |
| Idaho | 0 | 52 | 0 | 0 | 4,727 | 0 | 748 | 0 | 32 | 7 | 13 | 748 | 0 |
| Illinois | 0 | 39 | 0 | 13 | 2,432 | 0 | 0 | 0 | 52 | 0 | 0 | 3,493 | 72 |
| Indiana | 0 | 52 | 0 | 0 | 8,844 | 0 | 3,166 | 0 | 40 | 12 | 0 | 4,222 | 0 |
| Kansas | 0 | 52 | 0 | 0 | 2,801 | 0 | 323 | 5 | 34 | 0 | 18 | 578 | 0 |
| Kentucky | 0 | 39 | 13 | 0 | 3,604 | 537 | 85 | 0 | 13 | 0 | 39 | 97 | 0 |
| Louisiana | 0 | 52 | 0 | 0 | 5,842 | 0 | 502 | 0 | 31 | 8 | 13 | 4,183 | 0 |
| Massachusetts | 0 | 51 | 0 | 1 | 4,567 | 0 | 574 | 0 | 40 | 8 | 4 | 2,120 | 223 |
| Maryland | 0 | 52 | 0 | 0 | 3,076 | 0 | 237 | 0 | 13 | 8 | 31 | 544 | 0 |
| Maine | 0 | 52 | 0 | 0 | 2,343 | 0 | 96 | 0 | 22 | 0 | 30 | 184 | 0 |
| Michigan | 0 | 52 | 0 | 0 | 5,888 | 0 | 321 | 0 | 13 | 8 | 31 | 501 | 0 |
| Minnesota | 0 | 51 | 1 | 0 | 3,924 | 156 | 308 | 0 | 38 | 0 | 14 | 381 | 172 |
| Missouri | 0 | 52 | 0 | 0 | 4,408 | 0 | 471 | 0 | 41 | 8 | 3 | 1,112 | 68 |
| Mississippi | 0 | 52 | 0 | 0 | 3,280 | 0 | 626 | 1 | 21 | 8 | 23 | 899 | 0 |
| Montana | 0 | 52 | 0 | 0 | 3,960 | 0 | 143 | 0 | 3 | 0 | 49 | 175 | 0 |
| North Carolina | 0 | 52 | 0 | 0 | 2,747 | 0 | 823 | 2 | 27 | 8 | 17 | 1,224 | 0 |
| North Dakota | 0 | 52 | 0 | 0 | 3,900 | 0 | 915 | 0 | 45 | 0 | 7 | 1,143 | 0 |
| Nebraska | 0 | 52 | 0 | 0 | 1,813 | 0 | 43 | 3 | 9 | 0 | 43 | 178 | 39 |
| New Hampshire | 0 | 49 | 0 | 3 | 4,222 | 0 | 81 | 0 | 13 | 0 | 39 | 2,029 | 0 |
| New Jersey | 0 | 49 | 0 | 3 | 6,217 | 0 | 539 | 0 | 44 | 0 | 8 | 2,240 | 176 |
| New Mexico | 0 | 52 | 0 | 0 | 4,243 | 0 | 36 | 0 | 13 | 0 | 39 | 140 | 0 |
| Nevada | 0 | 52 | 0 | 0 | 4,746 | 0 | 1 | 0 | 26 | 0 | 26 | 1 | 0 |
| New York | 0 | 52 | 0 | 0 | 7,651 | 0 | 582 | 0 | 38 | 4 | 10 | 1,826 | 0 |
| Ohio | 0 | 52 | 0 | 0 | 3,292 | 0 | 1,098 | 6 | 40 | 8 | 4 | 1,300 | 0 |
| Oklahoma | 0 | 52 | 0 | 0 | 3,172 | 0 | 941 | 3 | 30 | 8 | 14 | 1,574 | 0 |
| Oregon | 0 | 46 | 0 | 6 | 3,837 | 0 | 87 | 0 | 34 | 0 | 18 | 1,044 | 461 |
| Pennsylvania | 0 | 52 | 0 | 0 | 6,195 | 0 | 81 | 0 | 37 | 4 | 11 | 305 | 0 |
| Rhode Island | 0 | 52 | 0 | 0 | 4,148 | 0 | 335 | 0 | 43 | 4 | 5 | 1,416 | 229 |
| South Carolina | 0 | 52 | 0 | 0 | 6,718 | 0 | 86 | 0 | 36 | 12 | 4 | 100 | 84 |
| South Dakota | 0 | 52 | 0 | 0 | 4,111 | 0 | 146 | 0 | 25 | 0 | 27 | 146 | 0 |
| Tennessee | 0 | 52 | 0 | 0 | 13,231 | 0 | 1,552 | 0 | 35 | 8 | 9 | 1,543 | 120 |
| Texas | 0 | 52 | 0 | 0 | 5,631 | 0 | 862 | 2 | 36 | 16 | 0 | 1,105 | 114 |
| Utah | 0 | 52 | 0 | 0 | 2,127 | 0 | 266 | 4 | 29 | 12 | 11 | 353 | 184 |
| Virginia | 0 | 39 | 13 | 0 | 4,485 | 537 | 1,108 | 4 | 0 | 10 | 42 | 2,576 | 6 |
| Vermont | 0 | 39 | 0 | 13 | 1,941 | 0 | 0 | 0 | 26 | 0 | 26 | 260 | 0 |
| Washington | 0 | 52 | 0 | 0 | 3,829 | 0 | 293 | 0 | 35 | 0 | 17 | 977 | 0 |
| Wisconsin | 0 | 48 | 0 | 4 | 4,068 | 0 | 511 | 0 | 48 | 4 | 0 | 7,787 | 223 |
| West Virginia | 0 | 52 | 0 | 0 | 10,655 | 0 | 904 | 0 | 52 | 0 | 0 | 1,420 | 0 |
| Wyoming | 0 | 36 | 13 | 3 | 1,868 | 537 | 79 | 0 | 39 | 0 | 13 | 605 | 0 |
| Total | 0 | 2,516 | 66 | 70 | 250,989 | 2,841 | 22,170 | 41 | 1,505 | 210 | 937 | 60,822 | 2,798 |

## Code changes and Ohio

The old and new readers saw identical public rows. **60,822** literal grade, subject and code combinations leave planning. Of those, 21,875 remain visible with a conflict and 45 with a source hold. Another 752 have alternate spellings, 1,092 changed catalog and 37,058 changed under the reader's grade or content filters. The 2,798 additions are counted independently. Investigate these differences before release. This comparison does not delete any rows.

**Ohio** has 1,300 removals from planning. Of those, 1,098 still display with conflicts and 175 have alternate spellings. The other 27 comprise 25 ELA placeholders and two bullet characters from science. None of the 58,514 Ohio row identities changed during the import. Verify the saved selections and taught marks against the destination. Ohio uses the [existing-state migration](STANDARDS_LOAD.md#staging-and-ohio), never first activation.

## Reproduce the full report

Use a private directory on the approved development drive. Export the ordered public rows as gzip JSON lines, including framework and standard IDs. Do not include teacher records. Run the baseline script from a clean c90bbfeb environment with that checkout first on PYTHONPATH. Then return to the new checkout.

~~~sh
python /path/to/new/scripts/capture_standards_baseline.py staged.ndjson.gz before.json
python -m scripts.standards_launch report --catalog staged.ndjson.gz --before before.json
~~~

The report refuses a changed input digest. The rehearsal digest was **2562c9d207bb637f4bb0872125797adeac5ef5cfd40c9580997692304a7a2db3**. Inspect scoreboard.csv by state, grade-lists.csv for short lists, collection.csv for references and written reasons, and code-changes.csv for every dropped or added spelling, grade, subject and visibility. Run without the two input options to regenerate just the source inventory. Keep the large report and seed files out of Git.

The [load runbook](STANDARDS_LOAD.md#release-boundary) stops before production. Activation, publication and deployment have not been authorized.
