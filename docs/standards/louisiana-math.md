# Louisiana K–8 mathematics

The [Louisiana Department of Education’s transition FAQ, page 1](https://doe.louisiana.gov/docs/default-source/teacher-toolbox-resources/k-12-lssm-faq.pdf#page=1) links the [K–12 mathematics publication updated December 21, 2017](https://doe.louisiana.gov/docs/default-source/teacher-toolbox-resources/louisiana-student-standards-for-k-12-math.pdf?sfvrsn=86bb8a1f_0). Keep that file for 2026–27. The department schedules full implementation of the revised edition for 2027–28. Collect and review that change as a separate edition.

Use the four parts defined on PDF page 3. Join the grade and domain from the right margin to the cluster letter and numbered standard. For example, page 19 contains 3.NBT.A.3. Numbering continues across clusters and restarts at each domain. Keep lettered subparts and applicable footnotes with the parent. Skip the practice standards and grade summaries. Page 30 introduces sixth grade, whose first content table starts on page 31.

| Grade | PDF pages | Numbered content standards |
|---|---|---:|
| K | 9–11 | 23 |
| 1 | 12–14 | 22 |
| 2 | 15–17 | 26 |
| 3 | 18–21 | 26 |
| 4 | 22–25 | 29 |
| 5 | 26–29 | 26 |
| 6 | 30–34 | 29 |
| 7 | 35–38 | 24 |
| 8 | 39–42 | 28 |
| **Total** | | **233** |

Check the wrapped range ending at 900 on page 16, the grade 3 cluster note on page 19, the grade 4 assessment qualification on page 25 and the fraction example spanning pages 27–28. Compare the symbol for a blank on page 13, degrees on page 32, π² on page 39 and the signs of the exponents on page 40 against the rendered PDF. In text, `3^(-5)` represents a negative exponent. The grade 8 course boundary ends before Algebra I on page 43. The [Louisiana course record](../../src/lms_agents/config/standards_exceptions/LA.json) describes the high school placement decision.

Save the linked file as `la-math-2017.pdf` outside Git. Reproduce the inactive preview with the command below.

~~~sh
python -m scripts.preview_standards_editions /path/to/publications --only la-math-2017
~~~
