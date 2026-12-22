# Washington ELA transition preview

[OSPI](https://ospi.k12.wa.us/student-success/resources-subject-area/english-language-arts/english-language-arts-learning-standards) allows districts to explore and use the new standards in 2026–27. They become required in 2027–28. [Bulletin 026-26](https://ospi.k12.wa.us/sites/default/files/2026-08/bulletin-026-26.pdf) gives the transition dates. The source index now includes this optional edition for comparison and local staging. The standalone preview below does not write to the database or grant approval.

Keep the [November 2026 v4.0 workbook](https://ospi.k12.wa.us/sites/default/files/2026-08/ela26-final-adoption-spreadsheet.xlsx) as `wa-ela-2026.xlsx` and the [PDF](https://ospi.k12.wa.us/sites/default/files/2026-08/wa-learning-standards-ela.pdf) as `wa-ela-2026.pdf` in a local folder outside the repository. Run from the repository root.

```text
python -m scripts.preview_wa_ela PATH_TO_FOLDER
python -m scripts.preview_wa_ela PATH_TO_FOLDER --include-statements
```

The first command prints counts, exclusions and differences. The second includes the workbook text for each grade. Both verify the file fingerprints. Use the **ELA26 and Connections** sheet, columns A–F. Keep lettered subparts with the parent. Normalize range dashes in identifiers and preserve the high school bands.

| Grade or band | Standards per grade |
| --- | ---: |
| K | 21 |
| 1–6 | 26 |
| 7–8 | 25 |
| 9–10 and 11–12 | 24 |

All 297 printed positions occur on PDF pages 16–89. Both files defer the same 22 positions, leaving 275 distinct identifiers across 323 grade placements. The workbook text for 77 identifiers does not match the opening text under the corresponding PDF heading after whitespace normalization. These differences include typography, spelling and wording. Inspect the returned codes, especially `ELA.K.R.1` and `ELA.9-10.R.6`. The prefix check tolerates following section headings and cannot detect additional material at the end of an otherwise matching statement. It grants no approval.

The registered reader requires both pinned files and exactly the same 77 discrepancy codes. These affect 106 grade placements and are held separately from math. Every ELA grade has at least one held code. A state spot check cannot release these lists. Resolve the discrepancies through the individual review process and confirm district adoption before any change to the active edition.
