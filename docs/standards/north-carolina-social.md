# North Carolina social studies objectives

The [Department of Public Instruction](https://www.dpi.nc.gov/districts-schools/classroom-resources/office-teaching-and-learning/standard-course-study/social-studies/standard-course-study-supporting-resources) publishes one English standards document for each of grades K–8. Download the original plain text exports unchanged, including the byte order mark and line endings. The documents end with March 11, 2026. A live edit changes the file fingerprint and requires a fresh comparison.

| Export | Objectives |
|---|---:|
| [nc-K.txt](https://docs.google.com/document/d/1JLvf2jiT07OBWCb4rOKCK-YRUS66FWqTyD_J71kV0lk/export?format=txt) | 17 |
| [nc-1.txt](https://docs.google.com/document/d/1NIPRgOAywgOSoBThlZXhOyGAI-e66Xx49YUmDrLOy8k/export?format=txt) | 18 |
| [nc-2.txt](https://docs.google.com/document/d/1LL0DBlj7Dws8gntoYdrhuQULweEcVrAdNpZWHnQ5pIc/export?format=txt) | 14 |
| [nc-3.txt](https://docs.google.com/document/d/1czRPx2zsIoXZkGPfyWOkKPzOPSzm0JDt_XP4pn_SDmw/export?format=txt) | 14 |
| [nc-4.txt](https://docs.google.com/document/d/1MOh9iSc-PaTY5Sq9p5qkJ-jNsba-LBa_bkpVNHJCwjs/export?format=txt) | 19 |
| [nc-5.txt](https://docs.google.com/document/d/1FT109PrHIgA9erGpL1YPNoY4ZZTDfWYUTJ1R4auJPis/export?format=txt) | 23 |
| [nc-6.txt](https://docs.google.com/document/d/1SZ-y8aq5uO1PkLl19AmRHSkRmaJJjAn3naOTWSQCo4Y/export?format=txt) | 18 |
| [nc-7.txt](https://docs.google.com/document/d/1j1obTvTxvPV6TI9WcWSNZN7j_Oy3ce45xAtqr2CjHe0/export?format=txt) | 20 |
| [nc-8.txt](https://docs.google.com/document/d/1vFQYnicddNAgxi1mm2IHnbIP36-DcMgfo-oy3jBJkGE/export?format=txt) | 25 |

Use the **social_bundle** function in the [reader](../../scripts/standards_nc_social.py) on the directory of original files. Save the returned bytes as **nc-social-2026.zip**. The function checks each fingerprint and fixes archive order and metadata for repeatable comparison.

The 168 grade objectives come from the Objectives column. Parent standards and repeated inquiry indicators are outside this count. The same inquiry identifiers mean different things across grade bands. Do not infer an annual scope for those indicators.

The export joins K.C&G.1.2 to K.C&G.1.3. Split at the printed identifier and keep both for manual review. Preserve the spaces and punctuation as printed in four first-grade behavioral objectives, two fifth-grade geography objectives, three sixth-grade civics objectives and one eighth-grade geography objective. These require individual review. No code was silently repaired.

After grade 8, the agency lists four named high school courses. Check the specific course before assigning any high school objectives.
