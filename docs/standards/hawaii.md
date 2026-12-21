# Hawaiʻi English language arts and social studies

## English language arts

The [HIDOE standards index](https://learningdesign.hawaiipublicschools.org/standards-based-content)
identifies the [Hawaiʻi Common Core ELA document](https://docs.google.com/document/d/1IJBp5DMmlPSO2ftfvgPQ8dLJMMfq71XR1LLH4HIrtnQ/edit?usp=sharing)
for implementation in school year 2025–26. Retain the original `hi-ela-2025.docx` snapshot
with the hash in the manifest. A second [Word export](https://docs.google.com/document/d/1IJBp5DMmlPSO2ftfvgPQ8dLJMMfq71XR1LLH4HIrtnQ/export?format=docx)
had different package bytes and the same 423 extracted records. A new export must
go through source comparison. The digest check still applies.

The grade columns contain 423 parent standards with 493 placements. The reader
preserves lettered parts, nested skills and the separate continuation rows for
RI.2 and W.6. It leaves out the contents, anchor summaries, navigation labels and
seven explicit “Not addressed” placeholders. The published 9/10 and 11/12 codes
remain with the two grades they cover.

## Social studies

Download all 14 core HCSSS PDFs from the [HIDOE grade and course index](https://hawaiipublicschools.org/academics/subject-matter-standards/).
Use the original filenames listed by `scripts/standards_hawaii_social.py`.
Keep the separate high school elective files out of the core archive. Run
`python -m scripts.standards_hawaii_social DIRECTORY` once to verify every document
hash and create `hi-social-2018.zip` in that directory. The packer preserves
the PDFs byte for byte with fixed ZIP entry metadata and order.

The reader separates inquiry and content standards from the anchor, topic,
sample question and sample concept columns. Codes beginning SS.7HHK and SS.7PI
identify the two grade 7 courses. Grades 9–12 cover Modern History of Hawaiʻi,
Participation in a Democracy, United States History and Government, and World History
and Culture. Course selection still matters. The 431 published occurrences produce
291 unique codes and 660 grade placements.

The shared catalog uses one description for each code. For comparison it records
the first inquiry copy in agency index order. Six codes differ across course or
grade copies and require individual review before use.

| Codes | What to compare |
| --- | --- |
| SS.K-2.5.3 | Kindergarten and grades 1–2 differ in hyphenation. |
| SS.6-8.5.1 and SS.6-8.5.4 | Compare Pacific Island Studies to the other middle school tables. |
| SS.9-12.1.1 | Participation in a Democracy lacks the opening words in the extracted text. |
| SS.9-12.4.2 | United States History and Government differs in its technology examples. |
| SS.9-12.5.4 | The four courses split between two articles before “problem or issue”. |

The grade 1 label `SS 1.3.17.1` retains its printed space and also needs individual
review. The archive and index alone provide no approval to activate a list.
