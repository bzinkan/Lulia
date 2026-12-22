# Utah mathematics, January 2016

The [Utah State Board of Education](https://schools.utah.gov/curr/mathematics/core) lists these two grade-based core documents. The [November 2026 board summary, pp. 1–2](https://www.schools.utah.gov/board/utah/meetings/_meetingsummaries_/November2026BoardSummary.pdf#page=1) reports that the board approved revisions for grades 3–8. Both comparison records carry that warning. Confirm the effective edition before any activation. Check revised files independently when available.

| Source file | Grades | PDF pages | Content by grade |
| --- | --- | --- | --- |
| [ut-math-elementary-2016.pdf](https://schools.utah.gov/curr/mathematics/_mathematics_/_core/_utah_core_standards_tab_/CoreStandardsElementaryLevels.pdf) | K–5 | 14–17, 20–23, 26–29, 32–37, 40–45, 48–53 | 22, 22, 26, 25, 28, 26 |
| [ut-math-middle-2016.pdf](https://schools.utah.gov/curr/mathematics/_mathematics_/_core/_utah_core_standards_tab_/CoreStandardsMiddleSchool.pdf) | 6–8 | 15–21, 24–29, 32–37 | 29, 24, 29 |

The [reader](../../scripts/standards_ut_math.py) checks all eight practice headings at each grade and indexes the 231 content standards separately. It uses the printed code prefix within each table. For example, the footer of elementary PDF page 29 reads Grade 3 while the standards on that page finish grade 2. Keep indented lettered clauses with their parent. Check the continuations on elementary pages 36, 43, 45 and 51 and middle school pages 20, 34 and 37.

For 8.NS.2 on middle school PDF page 33, the handwriting font outputs a product symbol in the text layer while the printed page shows π². Check that specific glyph in the rendered page and compare the exponents in 8.EE.1, including their signs. The reader keeps the printed 1.MD.5 and 8.NS.3 identifiers.

Save the original files under the names above outside Git. Compare both in a fresh process.

~~~sh
python -m scripts.preview_standards_editions /path/to/publications --only ut-math-elementary-2016
python -m scripts.preview_standards_editions /path/to/publications --only ut-math-middle-2016
~~~

The high school courses still require the teacher's course and pathway. These grade tables do not assign them to grades 9–12.
