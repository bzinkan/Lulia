# Nationwide standards launch review

December 21, 2026 · 50 states and DC · staging only

**Launch is pending.** Opening an imported list does not imply anyone checked it. The imported catalog rehearsal and the agency-file rehearsal are different measurements. This is a frozen development snapshot, not an inventory of production.

## Collection

Of 2,652 grade and subject lists, **1,557** have agency files and reproducible readers. **215** have an [agency link and specific explanation](../src/lms_agents/config/standards_exceptions/) for why there is no separate list for that grade. **880** need research, including 273 in high school. The 190 references cover 41,642 identifiers counted per reference and 64,541 grade placements.

The inactive candidate rehearsal replayed all 48 state batches from the local binary staging archive. **31** qualify for a sample of three lists with five codes each. Use fresh forms for Minnesota, New York and North Carolina. Connecticut now qualifies. All 27 other pending samples retained identical database IDs, selections and digests. The other 17 batches still need individual review or broader subject coverage. No decisions were made. Preserve the ID-bound rows for any future transfer. Never rebuild a reviewed batch from source files on the destination.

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
| [Connecticut ELA](standards/connecticut-ela.md) | 13 | 1,518 |
| [North Carolina social studies](standards/north-carolina-social.md) | 9 | 1,527 |
| [Minnesota science](standards/minnesota-science.md) | 13 | 1,540 |
| [Connecticut mathematics](standards/connecticut-math.md) | 9 | 1,549 |
| [New York high school social studies](standards/new-york-high-social.md) | 4 | 1,553 |
| [Florida high school mathematics](standards/florida-high-math.md) | 4 | 1,557 |

The five new exceptions cover North Carolina high school social studies and Minnesota grade 12 mathematics under the indexed edition. The [Florida social studies rule attachment](https://flrules.org/gateway/reference.asp?No=Ref-19653) returned HTTP 403. Recheck adoption and applicability when the publication is accessible.

Alaska returned rejection pages. Arizona and Virginia denied file retrieval. Stop collection for those jurisdictions pending usable agency files. Further retrievals were blocked for Kentucky ELA, Michigan math, ELA and social studies and New Hampshire social studies. Florida science needs the applicable new publication. Oregon kindergarten social studies has conflicting text under K.G.GR.2. See the [collection notes](standards/). No access failure counts as an exception. An exception for a course does not verify a classroom's course assignment.

## What teachers can use

The [staging load](STANDARDS_LOAD.md) kept public IDs, embeddings and Ohio's already active catalog. It did not activate replacement editions. Teachers can open 2,526 unchecked state lists, including 1,159 with ambiguities. Of the other 126 positions, 66 have a national fallback and 60 have no selectable list. There are 78 read-only state code references and 48 links to agency guidance across those positions.

An exact match to published wording and grade placement recovers malformed early grades in New Jersey, Wisconsin and Wyoming. A reversed label by itself still provides no grade evidence. In a single public strand, otherwise identical prose that differs only by a final period after a lowercase word can agree. The original text and review digests stay exact. Wyoming grade 6–8 social studies requires a unique match to the printed grade band and wording when the legacy 5–8 band overlaps.

Compared with the prior rehearsal, 613 placements became selectable. Two North Carolina social studies codes left planning under new review holds, grade 1 `1 B.1.2` and grade 5 `5 G 1.4`. See the [publication notes](standards/north-carolina-social.md). The net gain was 611 placements. Ten formerly empty positions gained a selectable list.

The picker was exercised offline against all 2,652 groups from the same staging export. After removing held codes from new selections and including the national tier for missing lists, all 254,441 selectable code placements and all 2,652 coverage labels matched this report. That replay supplied staged rows to the real query function. A separate authenticated Create test checked selection and preservation of an exact national ID against PostgreSQL. A search with zero hits and a fully disputed state list must never substitute a national selection.

The table counts grade placements, so a code available for three grades counts three times. A list is thin here if it has fewer than five usable state codes. This reporting threshold does not change eligibility. Forty-one state lists qualify, including one with no usable codes in grade 2 science in Utah. In addition to conflicts, 50 code placements have other source holds. No spot checks or per-list approvals have been recorded. Review [the evidence rules](STANDARDS_REVIEW.md#record-the-evidence) on durable candidate rows before activating anything.

| State | Spot-checked | Unchecked | National | No list | Usable state codes | National codes | Conflict holds | Thin | Indexed | Exceptions | Open | Dropped | Added |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Alaska | 0 | 36 | 13 | 3 | 3,041 | 537 | 37 | 0 | 0 | 4 | 48 | 2,377 | 0 |
| Alabama | 0 | 52 | 0 | 0 | 8,218 | 0 | 555 | 0 | 34 | 8 | 10 | 784 | 0 |
| Arkansas | 0 | 52 | 0 | 0 | 15,549 | 0 | 685 | 0 | 22 | 12 | 18 | 1,946 | 0 |
| Arizona | 0 | 52 | 0 | 0 | 4,300 | 0 | 246 | 1 | 0 | 4 | 48 | 527 | 0 |
| California | 0 | 39 | 0 | 13 | 2,612 | 0 | 194 | 0 | 47 | 5 | 0 | 869 | 0 |
| Colorado | 0 | 39 | 13 | 0 | 899 | 537 | 445 | 2 | 48 | 0 | 4 | 445 | 0 |
| Connecticut | 0 | 48 | 0 | 4 | 2,936 | 0 | 117 | 8 | 44 | 4 | 4 | 182 | 35 |
| the District of Columbia | 0 | 52 | 0 | 0 | 4,095 | 0 | 62 | 0 | 22 | 4 | 26 | 224 | 67 |
| Delaware | 0 | 48 | 0 | 4 | 2,111 | 0 | 18 | 0 | 26 | 0 | 26 | 195 | 0 |
| Florida | 0 | 52 | 0 | 0 | 19,002 | 0 | 72 | 0 | 26 | 0 | 26 | 220 | 0 |
| Georgia | 0 | 52 | 0 | 0 | 5,870 | 0 | 505 | 0 | 52 | 0 | 0 | 1,483 | 377 |
| Hawaii | 0 | 52 | 0 | 0 | 3,827 | 0 | 13 | 0 | 13 | 0 | 39 | 13 | 0 |
| Iowa | 0 | 52 | 0 | 0 | 4,069 | 0 | 169 | 0 | 44 | 4 | 4 | 945 | 148 |
| Idaho | 0 | 52 | 0 | 0 | 4,734 | 0 | 741 | 0 | 32 | 7 | 13 | 741 | 0 |
| Illinois | 0 | 39 | 0 | 13 | 2,432 | 0 | 0 | 0 | 52 | 0 | 0 | 3,493 | 72 |
| Indiana | 0 | 52 | 0 | 0 | 8,851 | 0 | 3,159 | 0 | 40 | 12 | 0 | 4,215 | 0 |
| Kansas | 0 | 52 | 0 | 0 | 2,802 | 0 | 322 | 5 | 34 | 0 | 18 | 577 | 0 |
| Kentucky | 0 | 39 | 13 | 0 | 3,604 | 537 | 85 | 0 | 13 | 0 | 39 | 97 | 0 |
| Louisiana | 0 | 52 | 0 | 0 | 5,842 | 0 | 502 | 0 | 31 | 8 | 13 | 4,183 | 0 |
| Massachusetts | 0 | 51 | 0 | 1 | 4,699 | 0 | 442 | 0 | 40 | 8 | 4 | 1,988 | 223 |
| Maryland | 0 | 52 | 0 | 0 | 3,081 | 0 | 232 | 0 | 13 | 8 | 31 | 539 | 0 |
| Maine | 0 | 52 | 0 | 0 | 2,343 | 0 | 96 | 0 | 22 | 0 | 30 | 184 | 0 |
| Michigan | 0 | 52 | 0 | 0 | 5,888 | 0 | 321 | 0 | 13 | 8 | 31 | 501 | 0 |
| Minnesota | 0 | 51 | 1 | 0 | 3,924 | 156 | 308 | 0 | 51 | 1 | 0 | 381 | 172 |
| Missouri | 0 | 52 | 0 | 0 | 4,408 | 0 | 471 | 0 | 41 | 8 | 3 | 1,112 | 68 |
| Mississippi | 0 | 52 | 0 | 0 | 3,292 | 0 | 614 | 1 | 21 | 8 | 23 | 887 | 0 |
| Montana | 0 | 52 | 0 | 0 | 3,960 | 0 | 143 | 0 | 3 | 0 | 49 | 175 | 0 |
| North Carolina | 0 | 52 | 0 | 0 | 2,757 | 0 | 811 | 2 | 36 | 12 | 4 | 1,214 | 0 |
| North Dakota | 0 | 52 | 0 | 0 | 3,913 | 0 | 902 | 0 | 45 | 0 | 7 | 1,130 | 0 |
| Nebraska | 0 | 52 | 0 | 0 | 1,813 | 0 | 43 | 3 | 9 | 0 | 43 | 178 | 39 |
| New Hampshire | 0 | 49 | 0 | 3 | 4,222 | 0 | 81 | 0 | 13 | 0 | 39 | 2,029 | 0 |
| New Jersey | 0 | 52 | 0 | 0 | 6,370 | 0 | 536 | 0 | 44 | 0 | 8 | 2,137 | 226 |
| New Mexico | 0 | 52 | 0 | 0 | 4,243 | 0 | 36 | 0 | 13 | 0 | 39 | 140 | 0 |
| Nevada | 0 | 52 | 0 | 0 | 4,746 | 0 | 1 | 0 | 26 | 0 | 26 | 1 | 0 |
| New York | 0 | 52 | 0 | 0 | 7,652 | 0 | 581 | 0 | 42 | 4 | 6 | 1,825 | 0 |
| Ohio | 0 | 52 | 0 | 0 | 3,297 | 0 | 1,093 | 6 | 40 | 8 | 4 | 1,295 | 0 |
| Oklahoma | 0 | 52 | 0 | 0 | 3,172 | 0 | 941 | 3 | 30 | 8 | 14 | 1,574 | 0 |
| Oregon | 0 | 46 | 0 | 6 | 3,837 | 0 | 87 | 0 | 34 | 0 | 18 | 1,044 | 461 |
| Pennsylvania | 0 | 52 | 0 | 0 | 6,197 | 0 | 79 | 0 | 37 | 4 | 11 | 303 | 0 |
| Rhode Island | 0 | 52 | 0 | 0 | 4,148 | 0 | 335 | 0 | 43 | 4 | 5 | 1,416 | 229 |
| South Carolina | 0 | 52 | 0 | 0 | 6,718 | 0 | 86 | 0 | 36 | 12 | 4 | 100 | 84 |
| South Dakota | 0 | 52 | 0 | 0 | 4,111 | 0 | 146 | 0 | 25 | 0 | 27 | 146 | 0 |
| Tennessee | 0 | 52 | 0 | 0 | 13,231 | 0 | 1,552 | 0 | 35 | 8 | 9 | 1,543 | 120 |
| Texas | 0 | 52 | 0 | 0 | 5,631 | 0 | 862 | 2 | 36 | 16 | 0 | 1,105 | 114 |
| Utah | 0 | 52 | 0 | 0 | 2,127 | 0 | 266 | 4 | 29 | 12 | 11 | 353 | 184 |
| Virginia | 0 | 39 | 13 | 0 | 4,485 | 537 | 1,108 | 4 | 0 | 10 | 42 | 2,576 | 6 |
| Vermont | 0 | 39 | 0 | 13 | 1,941 | 0 | 0 | 0 | 26 | 0 | 26 | 260 | 0 |
| Washington | 0 | 52 | 0 | 0 | 3,829 | 0 | 293 | 0 | 35 | 0 | 17 | 977 | 0 |
| Wisconsin | 0 | 52 | 0 | 0 | 4,200 | 0 | 511 | 0 | 48 | 4 | 0 | 7,718 | 286 |
| West Virginia | 0 | 52 | 0 | 0 | 10,655 | 0 | 904 | 0 | 52 | 0 | 0 | 1,420 | 0 |
| Wyoming | 0 | 39 | 13 | 0 | 1,916 | 537 | 61 | 0 | 39 | 0 | 13 | 567 | 10 |
| Total | 0 | 2,526 | 66 | 60 | 251,600 | 2,841 | 21,869 | 41 | 1,557 | 215 | 880 | 60,334 | 2,921 |

## Code changes and Ohio

The old and new readers saw identical public rows. **60,334** literal grade, subject and code combinations leave planning. Of those, 21,574 remain visible with a conflict and 47 with a source hold. Another 752 have alternate spellings, 532 changed catalog and 37,429 changed under the reader's grade or content filters. The 2,921 additions are counted independently. Investigate these differences before release. This comparison does not delete any rows.

**Ohio** has 1,295 removals from planning. Of those, 1,093 still display with conflicts and 175 have alternate spellings. The other 27 comprise 25 ELA placeholders and two bullet characters from science. None of the 58,514 Ohio row identities changed during the import. Verify the saved selections and taught marks against the destination. Ohio uses the [existing-state migration](STANDARDS_LOAD.md#staging-and-ohio), never first activation.

## Reproduce the full report

Use a private directory on the approved development drive. Export the ordered public rows as gzip JSON lines, including framework and standard IDs. Do not include teacher records. Run the baseline script from a clean c90bbfeb environment with that checkout first on PYTHONPATH. Then return to the new checkout.

~~~sh
python /path/to/new/scripts/capture_standards_baseline.py staged.ndjson.gz before.json
python -m scripts.standards_launch report --catalog staged.ndjson.gz --before before.json
~~~

The report refuses a changed input digest. The rehearsal digest was **2562c9d207bb637f4bb0872125797adeac5ef5cfd40c9580997692304a7a2db3**. Inspect scoreboard.csv by state, grade-lists.csv for short lists, collection.csv for references and written reasons, and code-changes.csv for every dropped or added spelling, grade, subject and visibility. Run without the two input options to regenerate just the source inventory. Keep the large report and seed files out of Git.

The [load runbook](STANDARDS_LOAD.md#release-boundary) stops before production. Activation, publication and deployment have not been authorized.
