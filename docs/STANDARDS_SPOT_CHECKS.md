# Brian’s state spot checks

Spot checks can follow launch. The imported copy stays labeled until a separate approved switch. Keep the private review folder together, including the sources subfolder.

## On Brian’s computer

1. Open **Start.html** in the private Spot-checks folder and choose a state. Start with Vermont and Connecticut for the empty lists.
2. Open the page or source row beside the code. The local PDF opens at the physical PDF page. For spreadsheets, text and other unpaginated formats, the link opens the actual row or paragraphs extracted from the pinned file. **Agency file** opens the publisher’s copy, archive or index.
3. Check the grade, subject, code and wording against that source. Choose **Pass** for a match, **Fail** for a discrepancy or **Clear** to leave an item undecided. A failure blocks the entire batch.
4. Click **Save progress** to pause, **Save blocked record** to report a problem or **Save passing record** after all 15 match. Keep the download. **Open saved record** resumes a review on another browser. Browser storage alone can be cleared.
5. Give the saved file to the release maintainer for validation. There is no need to edit JSON or run SQL. A saved review never publishes content, bypasses an individual hold or changes a class.

**Use the latest Oregon and Rhode Island forms.** The updated Oregon form covers grade 3 ELA, grade 8 science and grade 11 mathematics. The Rhode Island form covers grade 1 ELA, grade 6 mathematics and grade 9 science. Earlier records for those two states have stale digests. The [comparison report](standards/december-reader-check.md) lists the individual holds. The latest Kansas form remains current and W.6.10 remains on hold.

All 51 jurisdictions appear in the picker. The current snapshot has 41 eligible samples. Florida, Kentucky, Maryland, Michigan, Mississippi, Nebraska and South Dakota need broader coverage or individual review. Alaska, Arizona and Virginia have no staged batch. See [the download list](STANDARDS_DOWNLOADS.md). Do not substitute another state or repeat a subject to make up 15 checks.

## Maintainer workflow

Run this against the archived sample and its exact pinned publications, using an unused output directory. Keep private PDFs, review files and staging archives outside Git.

```text
python -m scripts.standards_spot_checks build <sample-folder> <publications> <new-private-folder>
python -m scripts.standards_spot_checks record <saved-file>
python -m scripts.standards_spot_checks record <saved-file> --apply
```

The sample folder contains the staging readback’s pending-reviews.json and sampled-codes.csv. The page index binds each location to the reference and grade/code. For new publications or a resampled code, confirm the actual page, tab, row or paragraph in the agency file and update the matching entry in scripts/standards_sample_pages.json. Never default a missing locator to the cover page. Rebuild the folder when a batch changes.

The record command defaults to validation only. It checks the reviewer name, date, current edition, deterministic draw, batch and list digests. It accepts a complete pass or an explicit failure. The apply flag updates the repository’s state record only. Review the change in Git, including any superseded result. The downloaded file is a local review record, not an authenticated digital signature. Keep custody of Brian’s original. Activation rechecks actual database identities, eligibility and embeddings using the [switch procedure](STANDARDS_SWITCH.md). Never load or activate production from this workflow.
