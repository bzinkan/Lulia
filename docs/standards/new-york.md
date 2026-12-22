# New York high school science

The [New York State Education Department P–12 Science Learning Standards](https://www.nysed.gov/sites/default/files/programs/curriculum-instruction/p-12-science-learning-standards.pdf#page=54) include high school expectations in a shared grade band. Use the existing `ny-science-2016.pdf` without replacing earlier pages or remapping the high school band to individual courses.

The [reader](../../scripts/standards_north.py) extracts 79 high school expectations on PDF pages 54–83. Together with 142 unchanged K–8 expectations this gives 221 distinct identifiers and 594 grade placements. It keeps engineering markers, omits clarification and assessment notes and avoids repeated references below the performance tables.

Review these details directly in the agency document.

- On pages 54 and 60, the opening verbs immediately follow the labels HS-PS1-10 and HS-PS3-6. The verbs belong to the statements.
- On page 64 the printed HS-LS1-3 statement ends without a period. Preserve its wording.
- On pages 77, 79 and 81, the printed labels are `HS. ESS2-2`, `HS. ESS2-3`, `HS. ESS2-4` and `HS.ESS3-6`. Keep them separate from inferred hyphenated aliases. These four identifiers need review before automatic use.

[The mathematics publication, page 105](https://www.nysed.gov/sites/default/files/programs/standards-instruction/nys-next-generation-mathematics-p-12-standards.pdf#page=105) independently documents course-based high school mathematics. The [high school social studies file](https://www.nysed.gov/sites/default/files/programs/standards-instruction/framework-9-12-with-2017-updates.pdf) contains grade-specific material and still needs extraction. No high school social studies exception applies.
