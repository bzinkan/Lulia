# Hawaiʻi mathematics during the 2026 revision

The [Hawaiʻi Department of Education](https://hawaiipublicschools.org/academics/subject-matter-standards/) directs teachers to the [state mathematics team](https://sites.google.com/k12.hi.us/mathematics/standards). That page identifies the [original Common Core standards](https://www.thecorestandards.org/Math/) and lists when the revision takes effect. The [state implementation timeline](https://data.capitol.hawaii.gov/sessions/session2013/Testimony/INFO_TESTIMONY_EDN-EDU_02-08-13.pdf#page=4) and [2025 federal assessment review, p. 9](https://www.ed.gov/media/document/oese-ssa-key-documents-hawaii-assessment-peer-review-2025-110477.pdf#page=9) document the 2010 adoption.

For the 2026–27 comparison, keep the [adopted mathematics PDF](https://www.thecorestandards.org/wp-content/uploads/Math_Standards.pdf) under the state-specific name `hi-ccss-math-2010.pdf` outside Git. Supply the original publisher bytes to the existing Common Core reader. Its digest, code inventory, grade assignments and statement hashes must all match.

~~~sh
python -m scripts.preview_standards_editions /path/to/publications --only hi-ccss-math-2010
~~~

The 385 distinct codes yield 853 grade placements. Grades K–8 have 22, 21, 26, 25, 28, 26, 29, 24 and 28 standards respectively. The same 156 high school standards appear across grades 9–12 as a band. Confirm the course before using a high school expectation. A state comparison preserves the publisher’s literal codes and leaves approval pending. Imported prefixed spellings do not establish matches.

## Before changing editions

The [July 2026 revision](https://drive.google.com/file/d/18_9XgmoviYigqbGxCfjLxGQYkCmF_K-G/view) has its own school-level implementation schedule.

| School | First year |
| --- | --- |
| Elementary | 2027–28 |
| Middle | 2028–29 |
| High | 2029–30 |

Confirm the local school level and edition, particularly for grade 6. The new document lists separate high school courses beginning on PDF pages 74, 82, 93 and 102. Keep those courses separate from the current high school band. Changing the comparison edition needs a new source check, new row-bound review and a migration preserving selected and taught standards.
