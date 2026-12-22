# Alabama mathematics, 2019

Save the [agency's course of study](https://www.alabamaachieves.org/wp-content/uploads/2022/09/AS_2022923_CAS-2019-Alabama-Mathematics-COS_V1.0.pdf) as `al-math-2019.pdf` outside Git. The [other state copy](https://www.alabamaachieves.org/wp-content/uploads/2022/09/AS_2022923_2019-Alabama-Mathematics-COS_V1.0.pdf) has a different file digest. The [reader](../../scripts/standards_al_math.py) returned identical numbered statements on all 231 K–8 entries when run on the two copies. Only the first file passes the pinned file check.

| Grade | PDF pages | Numbered standards |
| --- | --- | ---: |
| K | 31–33 | 23 |
| 1 | 36–40 | 23 |
| 2 | 43–46 | 27 |
| 3 | 50–53 | 26 |
| 4 | 56–60 | 29 |
| 5 | 63–67 | 23 |
| 6 | 73–77 | 28 |
| 7 | 80–84 | 22 |
| 8 | 87–91 | 30 |

Use the printed page heading and the numbered column. Numbering restarts at each grade, so the comparison identifier adds the grade, as in `K.1` or `7.1`. Like Alabama ELA and social studies, this comparison covers the parent statements. Consult the publication for lettered subparts, examples and strand guidance. Keep the accelerated grades 7 and 8 pathway and high school courses separate.

On PDF page 63, compare the stacked fraction in 5.3 with 1/10. Page 66 prints 1/2, 1/4 and 1/8 in 5.16. The PDF groups the 5.16 marker and the neighboring strand heading on one line. The reader checks the number column and the fraction layout separately. Page 90 ends 8.28 without a final period. Preserve that punctuation and the suspended hyphen in 7.22.

Run `python -m scripts.check_standards_sources /path/to/publications` to compare the pinned file and grade-specific wording. The source check supplies evidence for review and leaves the live catalog unchanged.
