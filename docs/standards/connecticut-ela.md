# Connecticut English language arts

The [Connecticut State Department of Education](https://portal.ct.gov/sde/language-arts/literacy-english-language-arts/standards-frameworks-and-related-resources/ct-core-standards) publishes eleven ELA At-A-Glance documents for the core standards adopted in 2010. Use all eleven original PDFs. This edition covers the ELA tables. Separate social studies, science and technical-subject literacy expectations are outside its scope.

## Rebuild the offline archive

Save each PDF under its original filename in the same private directory. Run the following from the repository with the actual path to that directory.

~~~python
from pathlib import Path
from scripts.standards_ct_ela import ct_ela_bundle

directory = Path("/path/to/agency/files")
(directory / "ct-ela-2010.zip").write_bytes(ct_ela_bundle(directory))
~~~

The reader checks the hash of each PDF, uses fixed ZIP metadata, and keeps the band labels 9–10 and 11–12. The published grade counts from kindergarten to grade 12 are 41, 41, 40, 42, 43, 43, 41, 41, 41, 41, 41, 41 and 41. That is 455 distinct parent identifiers across 537 grade placements. Subparts remain with their parent and placeholders about later grades or inapplicability are excluded. The text layer in grades 2 and 3 loses the double-f ligature. The reader recognizes only the affected word patterns.

## Wording hold

In the [grade 3 publication](https://portal.ct.gov/-/media/sde/language-arts/ct-core-standards/ct-core-standards-for-ela-at-a-glance-grade-3.pdf?rev=21b827fb39ec492bacc51b7ee64f2e80&hash=FA5FF1844B984A64EC69201CCF6D0DDF#page=4), the fourth part of 3.L.4 ends mid-sentence. The original line is visible on PDF page 4 just above 3.L.5. The reader keeps that text exactly and the index flags 3.L.4 for review. Do not infer the omitted words from a national copy or treat the grade 3 list as spot-checked.
