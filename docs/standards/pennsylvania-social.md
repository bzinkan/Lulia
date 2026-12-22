# Pennsylvania social studies

December 21, 2026 · Grades 3, 6, 9 and 12 · 353 objectives across 392 placements

The [Pennsylvania State Board](https://www.pa.gov/agencies/stateboard/resources/regulations--policy/state-academic-standards) specifies January 11, 2003 for the civics, geography and history standards. The new economics standards took effect July 1, 2026. Use the effective Board appendix. The [department download page](https://www.pdesas.org/Page?pageId=11) also offers voluntary grade elaborations and links an economics document headed proposed rulemaking. Those files do not supply this reference.

| Original file | Pages | Grade 3 | Grade 6 | Grade 9 | Grade 12 |
| --- | --- | ---: | ---: | ---: | ---: |
| [pa-civics-2003.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/civicsandgovernment.pdf) | 6–14 | 36 | 36 | 36 | 36 |
| [pa-geography-2003.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/geography.pdf) | 5–13 | 11 | 11 | 11 | 11 |
| [pa-history-2003.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/e%20history%20web03.pdf) | 7–16 | 16 | 16 | 16 | 16 |
| [pa-economics-2026.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/economics%20standards%20%28appendix%20c-1%29.pdf) | 3–9 | 25 | 37 | 39 | 39 |
| Total | | 88 | 100 | 102 | 102 |

Keep each file unchanged in the same directory. Rebuild the offline archive with the [reader](../../scripts/standards_pa_social.py) using an environment variable pointing at that directory.

```python
from pathlib import Path
import os
from scripts.standards_pa_social import board_bundle

folder = Path(os.environ["AGENCY_FILES"])
(folder / "pa-social-2026.zip").write_bytes(board_bundle(folder))
```

The reader checks each original PDF digest before making or reading the archive. The benchmark columns give the strand and grade prefix. The letter at the start of each entry completes its identifier. Retain examples under the lettered entry and exclude cross-grade directions below the tables. The geography PDF’s sub-bullet glyph is normalized to a bullet. Economics retains its printed band identifiers. Each of the 39 high school economics objectives has two distinct placements, one in the grade 9 benchmark list and one in the grade 12 benchmark list. Both keep the same printed 9–12 code and statement. This preserves the scope across grades 9–12 without creating incomplete social studies lists in grades 10 and 11.

The economics tables continue at the top of pages 4–9. The earlier reader excluded eight identifiers above its vertical cutoff. The revised reader restores `6.2.3-5.E`, `6.3.3-5.A`, `6.3.3-5.F`, `6.1.6-8.E`, `6.1.6-8.L`, `6.2.6-8.E`, `6.3.6-8.A` and `6.3.6-8.F`. All 180 previously indexed statements retain their original wording fingerprints.

Geography `7.4.12.B` repeats one line across pages 12 and 13. Keep both occurrences and flag this statement for individual review. For grades K, 1, 2, 4, 5, 7 and 8 see the [Board benchmark decision](classroom-comparison.md). For grades 10 and 11, the [course guidance](grade-placement.md) explains the high school benchmarks. Economics alone supplies only part of their social studies content. No activation or approval is recorded.
