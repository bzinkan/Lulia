# Documented Common Core adoptions

The publisher’s grade tables are the source for these state collections.
Each jurisdiction also needs its own agency confirmation. Each state has its own
catalog identifiers, database rows, review status and history. A common publication
never shares a teacher's selections or another state’s review.

| Jurisdiction | Agency evidence | Included subjects |
| --- | --- | --- |
| District of Columbia | [OSSE standards of learning](https://osse.dc.gov/service/district-columbia-standards-learning-0) links both Common Core subjects. | ELA and mathematics |
| Delaware | DDOE links the publisher from both its [ELA standards](https://education.delaware.gov/educators/academic-support/standards-and-assessments/english-and-language-arts/standards/) and [mathematics standards](https://education.delaware.gov/educators/academic-support/standards-and-assessments/mathematics/de-math-standards/). | ELA and mathematics |
| New Hampshire | [Ed 306.29(b), 306.34(b) and Appendix II](https://www.gc.nh.gov/rules/state_agencies/ed300.html) specify the 2010 editions adopted by the board. Districts may opt out. The teacher notice asks teachers to confirm local alignment. | ELA and mathematics |
| Vermont | The Agency of Education identifies the editions in [ELA](https://education.vermont.gov/learning/content-areas/english-language-arts) and [mathematics](https://education.vermont.gov/learning/content-areas/mathematics). | ELA and mathematics |
| New Mexico | [NMPED’s adopted standards](https://web.ped.nm.gov/bureaus/instructional-materials/new-mexico-adopted-content-standards/) link its own [math PDF](https://web.ped.nm.gov/wp-content/uploads/2024/12/Math_Standards1.pdf). The state’s copy and publisher’s copy yielded identical text, codes and grade assignments for all 385 content standards. New Mexico ELA also requires state additions. | Mathematics only |

## Reproduce the index

Use the publisher’s [ELA PDF](https://www.thecorestandards.org/wp-content/uploads/ELA_Standards1.pdf)
and [math PDF](https://www.thecorestandards.org/wp-content/uploads/Math_Standards.pdf)
with the exact digests in `ccss_adoptions.json`. Preserve the publisher’s original
bytes in each registered file, named for example `dc-ccss-ela-2010.pdf`.
For New Mexico the state PDF has different container bytes. Use it as a separate
comparison file and keep the registered publisher digest unchanged.

- ELA uses the citation format on printed page 8. The reader follows the grade
  columns on pages 11–29, 36–55, 61–62 and 64–66. It includes the three secondary
  disciplinary literacy strands and keeps all lettered parts with their parent.
  It skips the anchor summaries and explicit placeholders. The result is 542
  unique codes with 740 grade placements per jurisdiction.
- Mathematics uses each printed domain and numbered content standard, including
  its subparts and examples. The general practice discussion and cluster headings
  are separate from these content lists. The high school category codes span
  grades 9–12. Teachers still need to select standards for the intended course.
  The result is 385 unique codes with 853 grade placements per jurisdiction.
- The math reader preserves the publisher's blank boxes on pages 15 and 23,
  distinguishes superscripts from note markers, groups the complex fraction on
  page 48, and distinguishes the bold vector and ordinary scalar on page 61.
  It uses caret notation for powers and underscores for subscripts.

These are 117 candidate lists. Rebuilding a comparison alone never approves
a list or changes a teacher’s existing records. Other jurisdictions need
direct confirmation of the exact edition and any local changes.

## Nevada requires a separate reader

The [Nevada ELA index](https://doe.nv.gov/offices/office-of-teaching-and-learning/english-language-arts)
links an [April 2025 grade-by-standard PDF](https://webapp-strapi-paas-prod-nde-001.azurewebsites.net/uploads/individual_k_12_ela_standards_dddc739714.pdf).
In an initial scan, 39 labels occurred more than once. For example, pages 24 and
26 reuse RL labels in the informational reading section. The history, science and
writing tables also contain repeated labels. Preserve the exact printed labels
and compare to the agency framework before any mapping. The publisher's
corresponding RI codes cannot settle this discrepancy.

The [Nevada mathematics index](https://doe.nv.gov/nevada-academic-standards/math/standards/)
provides ten state files covering kindergarten through grade 8 and high school.
The state [kindergarten file](https://webapp-strapi-paas-prod-nde-001.azurewebsites.net/uploads/nvcassmathstandardsk_5ffd0090b1.pdf)
prints cluster letters alongside the number sequence. Keep the original ten files
and check the identifiers and wording against each before adding Nevada. Neither
of these state collections is included in the 117 lists above.
