# Utah middle school social studies

[Utah State Board of Education rule R277-700-5(2) and (3)](https://schools.utah.gov/adminrules/R277-700) places both Utah History and United States History in the grades 7–8 core. It does not prescribe which year each course must meet. The [state social studies index](https://schools.utah.gov/curr/socialstudies) lists Utah Studies, United States History I and United States History II separately. Confirm the local course before using any grade assignment.

## Files and scope

Use [the December 2016 secondary standards](https://schools.utah.gov/curr/socialstudies/utah_core_standards/UtahCoreStandardsforSocialStudiesGrades712.pdf) for the numbered statements. Save the full PDF as `ut-social-7-12.pdf` and both grade guides under the names below, together outside Git. The guide title and social studies section on PDF page 11 supply grade placement evidence. Page numbers include the cover.

| Grade guide | Course | Course pages | Numbered statements | Counts by strand |
| --- | --- | --- | ---: | --- |
| [ut-parent-7.pdf](https://www.schools.utah.gov/curr/parentguides/ParentGuideGrade7.pdf#page=11) | [Utah Studies](https://schools.utah.gov/curr/socialstudies/utah_core_standards/UtahCoreStandardsforSocialStudiesGrades712.pdf#page=9) | 9–16 | 28 | 5, 8, 4, 6, 5 |
| [ut-parent-8.pdf](https://www.schools.utah.gov/curr/parentguides/ParentGuideGrade8.pdf#page=11) | [United States History I](https://schools.utah.gov/curr/socialstudies/utah_core_standards/UtahCoreStandardsforSocialStudiesGrades712.pdf#page=17) | 17–24 | 27 | 4, 4, 4, 4, 3, 4, 4 |

The [reader](../../scripts/standards_ut_secondary.py) checks all three file digests. Run `python -m scripts.check_standards_sources /path/to/publications --only ut-social-7-12` to compare all 55 statements to their recorded grade and wording. For a new edition, check both guides and the middle school rule again.

Keep the course prefix in every identifier. For example, `UT Standard 1.1` and `U.S. I Standard 1.1` have different expectations. A legacy letter or bare number cannot select either. Exclude the strand introductions and guiding questions. Retain course-specific parenthetical labels and punctuation. Check `UT Standard 1.2` across PDF pages 11–12 and the trailing comma in the subject tags on `UT Standard 2.6` on page 13.

The elementary comparison and high school course decisions remain separate. Any unmatched wording, legacy disputes and local course differences still require review. This comparison changes no saved selections or taught marks.
