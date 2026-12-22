# New Mexico English language arts

The [Public Education Department](https://web.ped.nm.gov/bureaus/instructional-materials/new-mexico-adopted-content-standards/) links both the Common Core standards and New Mexico’s additional standards. It excludes the state-specific additions from the statewide assessments. Keep the two sources together when reviewing a grade list.

| Local file | What to check |
| --- | --- |
| [nm-ela-2010.pdf](https://www.srca.nm.gov/wp-content/uploads/attachments/06.029.0013.pdf) | State Records Center copy of 6.29.13 NMAC, pp. 1–4. The [department’s copy](https://web.ped.nm.gov/wp-content/uploads/2024/12/English-Language-Arts-Common-Core-Standards-6.29.13-NMAC.pdf) has the same digest. |
| [nm-ela-2010-ccss.pdf](https://web.ped.nm.gov/wp-content/uploads/2024/12/ELA_Standards1.pdf) | For any identifier outside 6.29.13, compare the Common Core statement in this 66-page PDF. The [publisher’s file](https://www.thecorestandards.org/wp-content/uploads/ELA_Standards1.pdf) has the same digest. |

The [reader](../../scripts/standards_nm_ela.py) preserves the printed subsection paths as citations. For example, `6.29.13.8 B. (2)` identifies the grade 1 paragraph. Lettered subparts stay within the parent statement. The reader separates numbered paragraphs only where they describe distinct grades, in §8 B, E, G, H and §9 B. It keeps the common grade assignments in the other subsections and omits introductory part A. No state additions receive invented Common Core aliases.

Sections 8, 9 and 10 contain 20, six and two such additions respectively. Together they contribute 44 grade placements across the 13 lists. The two source documents yield 570 distinct identifiers and 784 placements including banded items. The five-page rule and the publisher document must both pass their digest checks.

~~~sh
python -m scripts.preview_standards_editions /path/to/publications --only nm-ela-2010
~~~

Keep the review pending until both documents have been checked against the staged sample.
