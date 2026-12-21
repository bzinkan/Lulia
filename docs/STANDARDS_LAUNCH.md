# Nationwide standards launch review

December 21, 2026 · 50 states and DC · staging only

**Launch is pending.** Opening an imported list does not imply anyone checked it. The imported catalog rehearsal and the agency-file rehearsal are different measurements. This is a frozen development snapshot, not an inventory of production.

## Collection

Of 2,652 grade and subject lists, **1,794** have agency files and reproducible readers. **215** have an [agency link and specific explanation](../src/lms_agents/config/standards_exceptions/) for why there is no separate list for that grade. **643** need research, including 199 in high school. The 209 references cover 49,109 identifiers counted per reference and 78,361 grade placements.

The inactive candidate rehearsal replayed all 48 state batches from the local binary staging archive with 44,026 row IDs. Pennsylvania has 39 economics codes stored separately at grades 9 and 12. **33** batches qualify for a sample of three lists with five codes each. Hawaiʻi and Montana now qualify. Use fresh forms for North Carolina and Pennsylvania. All 29 other pending samples retained identical database IDs, selections and digests. The other 15 batches still need individual review or broader subject coverage. No decisions were made. Preserve the ID-bound rows for any future transfer. Never rebuild a reviewed batch from source files on the destination.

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
| [Montana social studies](standards/montana-social.md) | 13 | 1,570 |
| [New Hampshire social studies](standards/new-hampshire-social.md) | 13 | 1,583 |
| [North Carolina high school ELA](standards/north-carolina-ela.md) | 4 | 1,587 |
| [New Mexico social studies](standards/new-mexico-social.md) | 13 | 1,600 |
| [Montana K–8 science](standards/montana-science.md) | 9 | 1,609 |
| [Hawaiʻi ELA](standards/hawaii.md) | 13 | 1,622 |
| [Pennsylvania social studies](standards/pennsylvania-social.md) | 2 | 1,624 |
| [Hawaiʻi social studies](standards/hawaii.md) | 13 | 1,637 |
| [Kansas social studies](standards/kansas-north-dakota-social.md) | 13 | 1,650 |
| [DC, Delaware, New Hampshire and Vermont ELA](standards/common-core-adoptions.md) | 52 | 1,702 |
| [North Dakota secondary social studies](standards/kansas-north-dakota-social.md) | 7 | 1,709 |
| [DC, Delaware, New Hampshire, New Mexico and Vermont math](standards/common-core-adoptions.md) | 65 | 1,774 |
| [Arkansas K–8 social studies](standards/arkansas-social.md) | 9 | 1,783 |
| [Oregon ELA and high school math](standards/oregon-grade-bands.md) | 11 | 1,794 |

Five prior exceptions cover North Carolina high school social studies and Minnesota grade 12 mathematics under the indexed edition. The [Florida social studies rule attachment](https://flrules.org/gateway/reference.asp?No=Ref-19653) returned HTTP 403. Recheck adoption and applicability when the publication is accessible.

Alaska returned rejection pages. Arizona and Virginia denied file retrieval. Stop collection for those jurisdictions pending usable agency files. Further retrievals were blocked for Kentucky and Nebraska ELA and Michigan math, ELA and social studies. Florida science needs the applicable new publication. Oregon kindergarten social studies has conflicting text under K.G.GR.2. See the [collection notes](standards/). No access failure counts as an exception. An exception for a course does not verify a classroom's course assignment.

## What teachers can use

The [staging load](STANDARDS_LOAD.md) kept public IDs, embeddings and Ohio's already active catalog. It did not activate replacement editions. Teachers can open 2,567 unchecked state lists, including 1,150 with ambiguities. Of the other 85 positions, 66 have a national fallback and 19 have no selectable list. There are 43 read-only state code references and 42 links to agency guidance across those positions.

An exact match to published wording and grade placement recovers malformed early grades in New Jersey, Wisconsin and Wyoming. A reversed label by itself still provides no grade evidence. In a single public strand, otherwise identical prose that differs only by a final period after a lowercase word can agree. The original text and review digests stay exact. Wyoming grade 6–8 social studies requires a unique match to the printed grade band and wording when the legacy 5–8 band overlaps.

Illinois, Oregon, California and Massachusetts legacy science rows can appear under social studies only when code, wording and grade attribution agree with the publication and the row passes the hold checks. Original IDs and labels stay intact. [The recovery notes](standards/legacy-recovery.md) explain the California, Massachusetts, Delaware and New Hampshire comparisons. Narrow print conventions in Oklahoma, Texas and Tennessee can reconcile matching text within a single hierarchy. These comparisons confer no review status.

Compared with the 1,637-list rehearsal, 452 placements became selectable and none left planning. [Alaska K–2 social studies](standards/alaska.md) regained 97 choices with grade evidence. The state copy remains unchecked. [Repeated entries](standards/repeated-leaves.md) accounted for the other 355 in West Virginia, Tennessee and Minnesota. All affected lists still contain other conflicts. Ohio had no additional changes.

Of the 19 remaining empty positions, 13 in Vermont and four in Connecticut have state sample candidates. Oregon kindergarten has a dispute and California grade 9 is a local elective year. Utah grade 2 science is a separate list with all options on hold.

The inactive file rehearsal replayed 49,148 row IDs in 48 states. Of 1,794 positions, 1,520 are candidates for 39 state samples, 168 require individual review and 106 have source holds. Arkansas, DC, Delaware, New Hampshire, New Mexico and Vermont gained samples. Kansas, North Dakota and Oregon require new forms. The other 30 samples are unchanged. No reviewer decision was inferred.

A rollback-only PostgreSQL rehearsal checked the picker across all 2,652 groups using the same staging export. The 256,717 selectable placements and all coverage labels matched this report. A separate authenticated Create test checked selection and preservation of an exact national ID. A search with zero hits and a fully disputed state list must never substitute a national selection.

The table counts grade placements, so a code available for three grades counts three times. A list is thin here if it has fewer than five usable state codes. This reporting threshold does not change eligibility. Forty state lists qualify, including one with no usable codes in grade 2 science in Utah. In addition to conflicts, 71 code placements have other source holds. No spot checks or per-list approvals have been recorded. Review [the evidence rules](STANDARDS_REVIEW.md#record-the-evidence) on durable candidate rows before activating anything.

| State | Spot-checked | Unchecked | National | No list | Usable state codes | National codes | Conflict holds | Thin | Indexed | Exceptions | Open | Dropped | Added |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Alaska | 0 | 39 | 13 | 0 | 3,138 | 537 | 37 | 0 | 0 | 4 | 48 | 2,312 | 32 |
| Alabama | 0 | 52 | 0 | 0 | 8,218 | 0 | 555 | 0 | 34 | 8 | 10 | 784 | 0 |
| Arkansas | 0 | 52 | 0 | 0 | 15,549 | 0 | 685 | 0 | 31 | 12 | 9 | 1,946 | 0 |
| Arizona | 0 | 52 | 0 | 0 | 4,300 | 0 | 246 | 1 | 0 | 4 | 48 | 527 | 0 |
| California | 0 | 51 | 0 | 1 | 2,679 | 0 | 194 | 1 | 47 | 5 | 0 | 891 | 89 |
| Colorado | 0 | 39 | 13 | 0 | 899 | 537 | 445 | 2 | 48 | 0 | 4 | 445 | 0 |
| Connecticut | 0 | 48 | 0 | 4 | 2,936 | 0 | 117 | 8 | 44 | 4 | 4 | 182 | 35 |
| the District of Columbia | 0 | 52 | 0 | 0 | 4,095 | 0 | 62 | 0 | 48 | 4 | 0 | 224 | 67 |
| Delaware | 0 | 52 | 0 | 0 | 2,179 | 0 | 18 | 0 | 52 | 0 | 0 | 195 | 68 |
| Florida | 0 | 52 | 0 | 0 | 19,002 | 0 | 72 | 0 | 26 | 0 | 26 | 220 | 0 |
| Georgia | 0 | 52 | 0 | 0 | 5,886 | 0 | 489 | 0 | 52 | 0 | 0 | 1,467 | 377 |
| Hawaii | 0 | 52 | 0 | 0 | 3,816 | 0 | 12 | 0 | 39 | 0 | 13 | 24 | 0 |
| Iowa | 0 | 52 | 0 | 0 | 4,069 | 0 | 169 | 0 | 44 | 4 | 4 | 945 | 148 |
| Idaho | 0 | 52 | 0 | 0 | 4,734 | 0 | 741 | 0 | 32 | 7 | 13 | 741 | 0 |
| Illinois | 0 | 52 | 0 | 0 | 2,802 | 0 | 0 | 0 | 52 | 0 | 0 | 3,493 | 442 |
| Indiana | 0 | 52 | 0 | 0 | 8,851 | 0 | 3,159 | 0 | 40 | 12 | 0 | 4,215 | 0 |
| Kansas | 0 | 52 | 0 | 0 | 2,819 | 0 | 305 | 5 | 47 | 0 | 5 | 560 | 0 |
| Kentucky | 0 | 39 | 13 | 0 | 3,623 | 537 | 66 | 0 | 13 | 0 | 39 | 78 | 0 |
| Louisiana | 0 | 52 | 0 | 0 | 5,842 | 0 | 502 | 0 | 31 | 8 | 13 | 4,183 | 0 |
| Massachusetts | 0 | 52 | 0 | 0 | 4,708 | 0 | 425 | 0 | 40 | 8 | 4 | 1,987 | 231 |
| Maryland | 0 | 52 | 0 | 0 | 3,081 | 0 | 232 | 0 | 13 | 8 | 31 | 539 | 0 |
| Maine | 0 | 52 | 0 | 0 | 2,343 | 0 | 96 | 0 | 22 | 0 | 30 | 184 | 0 |
| Michigan | 0 | 52 | 0 | 0 | 5,888 | 0 | 321 | 0 | 13 | 8 | 31 | 501 | 0 |
| Minnesota | 0 | 51 | 1 | 0 | 3,960 | 156 | 272 | 0 | 51 | 1 | 0 | 345 | 172 |
| Missouri | 0 | 52 | 0 | 0 | 4,415 | 0 | 464 | 0 | 41 | 8 | 3 | 1,105 | 68 |
| Mississippi | 0 | 52 | 0 | 0 | 3,292 | 0 | 614 | 1 | 21 | 8 | 23 | 887 | 0 |
| Montana | 0 | 52 | 0 | 0 | 3,960 | 0 | 143 | 0 | 25 | 0 | 27 | 175 | 0 |
| North Carolina | 0 | 52 | 0 | 0 | 2,847 | 0 | 631 | 0 | 40 | 12 | 0 | 1,124 | 0 |
| North Dakota | 0 | 52 | 0 | 0 | 3,913 | 0 | 902 | 0 | 52 | 0 | 0 | 1,130 | 0 |
| Nebraska | 0 | 52 | 0 | 0 | 1,813 | 0 | 43 | 3 | 9 | 0 | 43 | 178 | 39 |
| New Hampshire | 0 | 52 | 0 | 0 | 4,339 | 0 | 81 | 0 | 52 | 0 | 0 | 1,951 | 39 |
| New Jersey | 0 | 52 | 0 | 0 | 6,370 | 0 | 536 | 0 | 44 | 0 | 8 | 2,137 | 226 |
| New Mexico | 0 | 52 | 0 | 0 | 4,235 | 0 | 36 | 0 | 39 | 0 | 13 | 148 | 0 |
| Nevada | 0 | 52 | 0 | 0 | 4,746 | 0 | 1 | 0 | 26 | 0 | 26 | 1 | 0 |
| New York | 0 | 52 | 0 | 0 | 7,652 | 0 | 581 | 0 | 42 | 4 | 6 | 1,825 | 0 |
| Ohio | 0 | 52 | 0 | 0 | 3,297 | 0 | 1,093 | 6 | 40 | 8 | 4 | 1,295 | 0 |
| Oklahoma | 0 | 52 | 0 | 0 | 3,517 | 0 | 596 | 3 | 30 | 8 | 14 | 1,229 | 0 |
| Oregon | 0 | 51 | 0 | 1 | 4,265 | 0 | 87 | 0 | 45 | 0 | 7 | 1,044 | 889 |
| Pennsylvania | 0 | 52 | 0 | 0 | 6,196 | 0 | 79 | 0 | 39 | 4 | 9 | 304 | 0 |
| Rhode Island | 0 | 52 | 0 | 0 | 4,148 | 0 | 335 | 0 | 43 | 4 | 5 | 1,416 | 229 |
| South Carolina | 0 | 52 | 0 | 0 | 6,718 | 0 | 86 | 0 | 36 | 12 | 4 | 100 | 84 |
| South Dakota | 0 | 52 | 0 | 0 | 4,111 | 0 | 146 | 0 | 25 | 0 | 27 | 146 | 0 |
| Tennessee | 0 | 52 | 0 | 0 | 13,526 | 0 | 1,257 | 0 | 35 | 8 | 9 | 1,248 | 120 |
| Texas | 0 | 52 | 0 | 0 | 5,728 | 0 | 765 | 2 | 36 | 16 | 0 | 1,008 | 114 |
| Utah | 0 | 52 | 0 | 0 | 2,127 | 0 | 266 | 4 | 29 | 12 | 11 | 353 | 184 |
| Virginia | 0 | 39 | 13 | 0 | 4,485 | 537 | 1,108 | 4 | 0 | 10 | 42 | 2,576 | 6 |
| Vermont | 0 | 39 | 0 | 13 | 1,941 | 0 | 0 | 0 | 52 | 0 | 0 | 260 | 0 |
| Washington | 0 | 52 | 0 | 0 | 3,857 | 0 | 265 | 0 | 35 | 0 | 17 | 949 | 0 |
| Wisconsin | 0 | 52 | 0 | 0 | 4,200 | 0 | 511 | 0 | 48 | 4 | 0 | 7,718 | 286 |
| West Virginia | 0 | 52 | 0 | 0 | 10,845 | 0 | 714 | 0 | 52 | 0 | 0 | 1,230 | 0 |
| Wyoming | 0 | 39 | 13 | 0 | 1,916 | 537 | 61 | 0 | 39 | 0 | 13 | 567 | 10 |
| Total | 0 | 2,567 | 66 | 19 | 253,876 | 2,841 | 20,621 | 40 | 1,794 | 215 | 643 | 59,092 | 3,955 |

## Code changes and Ohio

The old and new readers saw identical public rows. **59,092** literal grade, subject and code combinations leave planning. Of those, 20,326 remain visible with a conflict and 68 with a source hold. Another 842 have alternate spellings, 37,856 changed under the reader's grade or content filters. The 3,955 additions are counted independently. Investigate these differences before release. This comparison does not delete any rows.

**Ohio** has 1,295 removals from planning. Of those, 1,093 still display with conflicts and 175 have alternate spellings. The other 27 comprise 25 ELA placeholders and two bullet characters from science. None of the 58,514 Ohio row identities changed during the import. Verify the saved selections and taught marks against the destination. Ohio uses the [existing-state migration](STANDARDS_LOAD.md#staging-and-ohio), never first activation.

## Reproduce the full report

Use a private directory on the approved development drive. Export the ordered public rows as gzip JSON lines, including framework and standard IDs. Do not include teacher records. Run the baseline script from a clean c90bbfeb environment with that checkout first on PYTHONPATH. Then return to the new checkout.

~~~sh
python /path/to/new/scripts/capture_standards_baseline.py staged.ndjson.gz before.json
python -m scripts.standards_launch report --catalog staged.ndjson.gz --before before.json
~~~

The report refuses a changed input digest. The rehearsal digest was **2562c9d207bb637f4bb0872125797adeac5ef5cfd40c9580997692304a7a2db3**. Inspect scoreboard.csv by state, grade-lists.csv for short lists, collection.csv for references and written reasons, and code-changes.csv for every dropped or added spelling, grade, subject and visibility. Run without the two input options to regenerate just the source inventory. Keep the large report and seed files out of Git.

The [load runbook](STANDARDS_LOAD.md#release-boundary) stops before production. Activation, publication and deployment have not been authorized.
