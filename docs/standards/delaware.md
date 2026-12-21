# Delaware social studies

The [Delaware Department of Education](https://education.delaware.gov/educators/academic-support/standards-and-assessments/social-studies/standards) publishes the K–12 benchmarks in four Word documents. Download all four using their original names to the same publication directory.

| File | Benchmarks |
|---|---:|
| [Civics](https://education.delaware.gov/wp-content/uploads/2024/06/DE-K-12-Civics-Standards-2018.docx) | 25 |
| [Economics](https://education.delaware.gov/wp-content/uploads/2024/06/DE-K-12-Economics-Standards-2018.docx) | 18 |
| [Geography](https://education.delaware.gov/wp-content/uploads/2024/06/DE-K-12-Geography-Standards-2018.docx) | 19 |
| [History](https://education.delaware.gov/wp-content/uploads/2024/06/DE-K-12-History-Standards-2018.docx) | 23 |

Run the [local packer](../../scripts/standards_delaware.py) once. It checks the four agency file hashes and writes a reproducible `de-social-2018.zip` in that directory. This ZIP is Lulia’s local bundle. The agency provides the four separate DOCX files.

~~~sh
python -m scripts.standards_delaware /path/to/publications
python -m scripts.preview_standards_editions /path/to/publications --only de-social-2018
~~~

Each benchmark belongs to its printed grade band. K–3 contains 19, grades 4–5 have 22, grades 6–8 have 23 and grades 9–12 have 21. That gives 85 benchmarks and 273 grade placements.

The four subject strands repeat labels across anchor standards. The reader qualifies each label with the strand and anchor number. For example, `History.4.9-12a` refers to History Anchor Standard Four, benchmark 9-12a. This is a local identifier for the printed hierarchy. Verify it alongside the document when reviewing the code. The reader keeps the four additional geography details and all 34 history details attached to the corresponding benchmarks and excludes introductory prose.
