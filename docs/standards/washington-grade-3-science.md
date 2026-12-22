# Washington grade 3 science in the imported catalog

**This list remains unverified.** The Environmental and Sustainability Education outline corresponds to a **2024 draft**. A teacher should check the district’s science edition before using these expectations. The [state adoption bulletin](https://ospi.k12.wa.us/sites/default/files/2026-10/bulletin-035-26.pdf#page=2) describes the transition. The separate [NGSS publication](https://www.nextgenscience.org/sites/default/files/AllTopic.pdf) used for the 2013 comparison does not list `3.ESE.1-1`.

## Why the code appeared twice

The grade 3 import gave the priority and its first child the same code. The [draft comparison on pages 17–18](https://ospi.k12.wa.us/sites/default/files/2024-10/draft-science-standards-crosswalk_0.pdf#page=17) distinguishes the priority `WA.3.ESE.1` from the three expectations that follow it. The existing Washington imports for K, 1, 2, 4, 5, middle school and high school also place three separate expectations under a broader priority.

| Level in the grade 3 import | What the reader keeps |
|---|---|
| Domain and guiding question | Both remain headings. |
| Priority carrying the repeated code | The complete project description remains on its original row. |
| `3.ESE.1-1` | The separate child about comparing sources and perspectives is available under its existing ID. |
| `3.ESE.1-2` and `3.ESE.1-3` | Both retain their codes, IDs and wording. |

[The reader](../../src/lms_agents/tools/standards_import_copies.py) requires the six original statements, exact parent relationships and one public Washington framework. It declines the choice if the outline, source scope, or eligibility changes. The comparison does not manufacture a corrected parent code. Restoring the child gives no publication credit and authorizes no switch of the active list.

## Verification

Run `pytest -q tests/test_standards_washington_science.py` inside the local API container. The [tests](../../tests/test_standards_washington_science.py) exercise both row orders, typed lookup, teacher overrides, changed wording, missing siblings, unexpected children, duplicate IDs, other editions and source holds.

A read-only replay of all 13 Washington science grades recovered one existing grade 3 placement, increasing its selectable count from 61 to 62. The number of conflicts resolved by the publication stayed at nine. All other grades kept their previous selectable IDs, and no stored records or review decisions changed.
