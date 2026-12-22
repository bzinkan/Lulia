# Repeated copies in historical standards imports

The [course and strand checks](../../src/lms_agents/tools/standards_leaf_copies.py) apply only to three pinned editions. They help teachers select an objective when the same exact published text appears twice and another entry shares its identifier. Every match remains an unchecked imported copy. The rule changes no teacher selection, taught mark, database row or review record.

## Evidence required

Both candidate leaves must carry the same literal code, wording and grade label. Every ancestor must belong to the same public framework, state, subject and grade span as its child. The code and complete statement must match the agency index for the requested grade. Other grades are evaluated independently. Missing parents, cycles, additional competing rows, private entries, source holds or a changed publication digest prevent this rule from selecting a row.

- **West Virginia mathematics** uses the [2024 filing](https://apps.sos.wv.gov/adlaw/csr/ruleview.aspx?document=17801). The two current copies must have identical paths through a printed cluster, strand and course. An older version must also resolve to the same course and the recognized older band. Course placement follows the grade-specific index even where the import describes a broader range. This check leaves the separate grade 9 procedure intact.
- **Tennessee social studies** uses the [2017 state publication](https://www.tn.gov/content/dam/tn/education/standards/ss/Social_Studies_Standards.pdf). One copy names the course and topic. Another places the topic at the root, followed by a student expectation. Match the topic exactly, allowing equivalent BC/BCE and AD/CE labels attached to the same dates. Check the complete parent text even where the historical domain column contains only its first 255 characters. Use the copy with the course heading.
- **Minnesota social studies** uses the [state's 2021 standards](https://education.mn.gov/MDE/dse/stds/soc). In the two Ethnic Studies outlines, the two competing rows must be the immediate parent headings of the two printed leaves. Both paths must match in full.

Where two paths are identical, a stable row ID determines the displayed copy only after proving equivalence. A typed code has to pass the same full-grade check as a Curriculum selection. The code alone cannot resolve a tie.
