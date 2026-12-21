# Pennsylvania social studies

December 21, 2026 · Grade 3 and grade 6 · 180 objectives

The [Pennsylvania State Board](https://www.pa.gov/agencies/stateboard/resources/regulations--policy/state-academic-standards) specifies January 11, 2003 for the civics, geography and history standards. The new economics standards took effect July 1, 2026. Use the effective Board appendix. The [department download page](https://www.pdesas.org/Page?pageId=11) also offers voluntary grade elaborations and links an economics document headed proposed rulemaking. Those files do not supply this reference.

| Original file | Pages | Grade 3 | Grade 6 |
| --- | --- | ---: | ---: |
| [pa-civics-2003.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/civicsandgovernment.pdf) | 6–14 | 36 | 36 |
| [pa-geography-2003.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/geography.pdf) | 5–13 | 11 | 11 |
| [pa-history-2003.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/e%20history%20web03.pdf) | 7–16 | 16 | 16 |
| [pa-economics-2026.pdf](https://www.pa.gov/content/dam/copapwp-pagov/en/stateboard/documents/regulations-and-statements/state-academic-standards/economics%20standards%20%28appendix%20c-1%29.pdf) | 3–9 | 22 | 32 |

Keep each file unchanged in the same directory. Rebuild the offline archive with the [reader](../../scripts/standards_pa_social.py) using an environment variable pointing at that directory.

```python
from pathlib import Path
import os
from scripts.standards_pa_social import board_bundle

folder = Path(os.environ["AGENCY_FILES"])
(folder / "pa-social-2026.zip").write_bytes(board_bundle(folder))
```

The reader checks each original PDF digest before making or reading the archive. The benchmark columns give the strand and grade prefix. The letter at the start of each entry completes its identifier. Retain examples under the lettered entry and exclude cross-grade directions below the tables. The geography PDF’s sub-bullet glyph is normalized to a bullet. Economics retains its 3–5 and 6–8 band identifiers. These shared requirements also apply in other years.

Only grades 3 and 6 have been indexed here. Do not present an economics-only resource as complete social studies coverage. The grade 9 and grade 12 benchmarks need to be reconciled with the entire 9–12 economics band. The other eleven grade lists remain unresolved. No activation or approval is recorded.
