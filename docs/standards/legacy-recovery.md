# Recovering unchecked social studies entries

The public catalog keeps its original database IDs. The picker and planning tools read a corrected view. A match never approves a list. Any unrelated wording, competing meaning or hold still prevents automatic use. These rules apply to public imports only.

## Early grade bands

The reversed text `1-K` provides no grade evidence on its own. In [Delaware](https://education.delaware.gov/educators/academic-support/standards-and-assessments/social-studies/standards), a qualified legacy code such as `C.1.K-3.b` maps to the published civics benchmark. Match the entire statement in all four grades. Do not accept the bare suffix or either changed history item. Seventeen rows qualify for each grade K through 3.

In [New Hampshire](new-hampshire-social.md), compare all 39 K–2 expectation IDs and texts. Where the imported text also includes the themes, compare the complete annotated text before checking the expectation separately. To reproduce the theme digests, read the pinned PDF with `new_hampshire_social(body, include_themes=True)` and compute `wording_digest` on each returned K–2 statement. Unknown continuations are ineligible.

## Misfiled subjects

A row already excluded from science for belonging to another subject can qualify as social studies only by an exact publication match. Never change its stored subject. Preserve a prior course selection until its owner removes it. Check the course picker, new plans, reopening by ID and marking as taught.

- [California](https://www2.cde.ca.gov/cacs/history?dl=1) uses an HSS prefix. Keep the grade-specific history titles distinct from science. For grade 12, accept only the unambiguous government identifiers 12.7 through 12.10. Economics and government reuse 12.1 through 12.6. Grade 9 remains an elective year.
- [Massachusetts](https://www.doe.mass.edu/frameworks/search/SubjectSearch.aspx?L1=HSS&L2=All) uses a prefix and zero-padded kindergarten topic items. Check the grade, kindergarten history domain and complete statement. Exclude preschool items.

The staging replay restored 89 California and eight Massachusetts placements, and removed 22 and 16 respectively from science. The eight unmatched Massachusetts statements stay out of automatic use. The detailed comparison retains every affected identifier.
