# Arkansas general science, grades K–8

The [state science index](https://dese.ade.arkansas.gov/Offices/learning-services/curriculum-support/science-standards-and-courses) lists general science separately from accelerated courses and supplemental content. Use the 2015 grade PDFs with their fall 2024 realignment. Only the student performance expectations on these PDF pages enter the grade list.

| Grade file | Grade | PDF pages | Statements |
|---|---|---|---:|
| [ar-science-K.pdf](https://dese.ade.arkansas.gov/Files/Kindergarten-general_science_LS.pdf) | K | 11, 13, 15, 17 | 13 |
| [ar-science-1.pdf](https://dese.ade.arkansas.gov/Files/First_Grade_general_science_LS.pdf) | 1 | 8, 10, 12, 13 | 12 |
| [ar-science-2.pdf](https://dese.ade.arkansas.gov/Files/Second_Grade_general_science_LS.pdf) | 2 | 5, 7, 9, 11 | 14 |
| [ar-science-3.pdf](https://dese.ade.arkansas.gov/Files/Third_Grade_general_science_LS.pdf) | 3 | 5, 7, 9, 11, 13 | 18 |
| [ar-science-4.pdf](https://dese.ade.arkansas.gov/Files/Fourth_Grade_general_science_LS.pdf) | 4 | 5, 6, 8, 11, 13 | 17 |
| [ar-science-5.pdf](https://dese.ade.arkansas.gov/Files/Fifth_Grade_general_science_LS.pdf) | 5 | 12, 14, 16, 18, 20 | 16 |
| [ar-science-6.pdf](https://dese.ade.arkansas.gov/Files/Sixth_Grade_general_science_LS.pdf) | 6 | 12, 14, 16, 18, 19, 21, 23 | 20 |
| [ar-science-7.pdf](https://dese.ade.arkansas.gov/Files/Seventh_Grade_general_science_LS.pdf) | 7 | 12, 14, 16, 18, 21, 23, 25, 26 | 22 |
| [ar-science-8.pdf](https://dese.ade.arkansas.gov/Files/Eighth_Grade_general_science_LS.pdf) | 8 | 11, 13, 16, 18, 21, 22, 24, 27 | 25 |

Save the nine PDFs under the listed file names. Recreate the private archive with the pinned reader.

~~~python
from pathlib import Path
from scripts.standards_ar_science import science_bundle

folder = Path("/path/to/publications")
(folder / "ar-science-2015.zip").write_bytes(science_bundle(folder))
~~~

Each file has a separate identity check. The nine lists contain 157 grade-specific codes. Keep the engineering stars and the decimal in 8-ESS1-4. Read the embedded font mapping in K–4 and check the possessives on K page 13, grade 3 page 5 and grade 4 page 11. Exclude clarifications, assessment boundaries, cross-references and the subsequent practices. Grade 8 page 27 places a clarification outside brackets after 8-ETS1-1. No state sample, approval or activation is implied.
