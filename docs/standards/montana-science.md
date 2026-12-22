# Montana K–8 science

The [Montana Office of Public Instruction](https://opi.mt.gov/Academic-Outcomes/Content-Standards/Science-Standards) publishes the [2016 science standards](https://opifiles.mt.gov/Portals/182/Page%20Files/K-12%20Content%20Standards%20%26%20Revision/Science/Montana-Science-Content-Standards-2016.pdf) and grade-level model curriculum guides. Pages 5–13 contain 124 K–8 content statements. The state publishes the statements as bullets and prints an NGSS identifier alongside the matching Montana standard in each guide. The reader uses the state’s wording, including Montana-specific context. No national wording is substituted.

## Rebuild the offline bundle

Save the standards PDF, six elementary guides and three middle-school guides from the OPI science page in one directory under the original filenames. Each guide has its own pinned digest in [the reader](../../scripts/standards_mt_science.py). From the repository, replace the example path with that directory.

~~~python
from pathlib import Path
from scripts.standards_mt_science import mt_science_bundle

folder = Path("/path/to/agency/files")
(folder / "mt-science-2016.zip").write_bytes(mt_science_bundle(folder))
~~~

The archive retains the original PDFs. Each bullet must match exactly once in the corresponding guide after whitespace normalization. The identifier must immediately follow the statement. The six elementary grades have 10, 9, 11, 15, 14 and 13 standards. The 52 middle-school statements span grades 6–8, giving 228 grade placements overall.

## Unresolved high school statements

The state publishes one high school band rather than four annual lists. The grade placement is documented in [the exception record](../../src/lms_agents/config/standards_exceptions/MT.json). Keep the identifier and wording review open. Comparison against the three high school guides found five bullets without an exact counterpart. They are the fourteenth Earth and space science bullet, the thirteenth, sixteenth and nineteenth life science bullets and the last physical science bullet. The physical science guide ends without the final statement on communication technologies. Do not infer an identifier, use a different edition to supply missing text or assign a course to a grade.
