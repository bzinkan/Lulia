# New Jersey high school social studies

The [New Jersey Department of Education](https://www.nj.gov/education/standards/socst/) publishes end-of-band expectations. The same indicators apply to the 9–12 band. The district decides the course sequence.

Place both state files beside one another for the offline checker.

| Document | Local name | PDF pages for 6.1, 6.2 and 6.3 |
|---|---|---|
| [By standard](https://www.nj.gov/education/standards/socst/docs/2020NJSLS-SS_by_Standard.pdf) | `nj-social-2020.pdf` | 53–73, 80–89, 96–97 |
| [By grade band](https://www.nj.gov/education/standards/socst/docs/2020NJSLS-SS_by_GradeBand.pdf) | `nj-social-2020-by-band.pdf` | 67–87, 88–97, 98–99 |

The [reader](../../scripts/standards_nj_high_social.py) checks the two file digests and compares all 266 occurrences in order. `high_school_evidence` returns the code, statement and both page numbers for every row. There are 179 occurrences for U.S. history, 81 for world history and 6 for active citizenship. The 264 distinct identifiers include two unresolved collisions. The catalog uses one comparison slot for each printed identifier. Each disputed slot uses the first printed text for comparison only. The evidence table pins both readings and their locations.

| Held identifier | By standard | By grade band | Distinct topics |
|---|---|---|---|
| 6.1.12.EconEM.5.a | 58–59 | 72–73 | Government regulation and corporate practices |
| 6.2.12.EconGE.1.a | 80 | 88 | National economic policies and commodity movements |

Each hold prevents automatic use and approval of the affected lists. Review these assignments with the agency before changing either code. Changes in either layout, a missing reading or a missing hold stop the file check.

A separate legacy conflict concerns postwar inflation and anti-poverty legislation. Pages 68 and 82 respectively in the two publications identify inflation as `6.1.12.EconNE.13.b` and the legislation as `6.1.12.EconNE.13.c`. The import uses the first label for both. Selection requires two matching public Era 13 trees in a single framework. Each must have the same pair of exact texts under the old label. Only an existing row for inflation may be used for that label. This operation leaves saved selections intact, creates no new code and records a source match that keeps the legacy list unverified.
