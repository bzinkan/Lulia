# Lulia Reader for school IT

Lulia Reader from SchoolPilot is a Chrome toolbar extension for Lulia Lesson Lab. A teacher can select a score report on a school website and review the chosen names and scores against a Lulia class before importing. [Chrome Web Store listing](https://chromewebstore.google.com/detail/lulia-reader/mbhfognbencdgpilbniopckpbkcjpfeb)

## Allow a pilot group

1. In Google Admin, open **Devices → Chrome → Apps & extensions**. Select the pilot teachers’ group or organizational unit.
2. Add the Chrome Web Store extension using item ID **mbhfognbencdgpilbniopckpbkcjpfeb**. Choose **Allow install** if teachers should opt in. Confirm the Chrome Web Store is available to that group.
3. Have a teacher use the unlisted Store link in their school Chrome profile. Record whether installation worked under the school’s existing policy or after IT approved it. [Google’s managed Chrome guidance](https://support.google.com/chrome/a/answer/6177431?hl=en)

## Check the installation with a teacher

1. Sign in to Lulia in the same profile. Open [Chrome Extension](https://lulialessonlab.com/chrome-extension). The six [practice activities](LULIA_READER_TEACHERS.md) work before installation and use fictional classes and prepared examples. No real school records are needed.
2. Return to that page after installation. Reader 1.7 and later can answer a local check automatically. A positive reply confirms Reader is available in that profile. If unconfirmed, check the item ID, version and enabled state in **Manage extensions**, then refresh Lulia and choose **Check again**. An older version, another profile or a delayed reply can all look the same. Verify any restriction in the school's policy before reporting a block.
3. Pin the three books in Chrome’s **Extensions** menu. Open a supported report with fictional data, click the books and check the sample in Reader. Test access to each required site separately. If a site disallows the panel, Reader may offer manual choices instead. Check file import as a fallback.

## Permissions and records

Reader 1.7 uses the same three permissions. The connection check uses the existing messaging channel with Lulia. Reader answers a status request only from the top-level `https://lulialessonlab.com/chrome-extension` page. It replies with `true`. This check reads no teaching page, collects no transfer and stores no installation record. It carries no account, class or student information. A teacher still has to click Reader to read a report.

Teachers review visible text in the tab before sharing it with Lulia. PDF files are chosen in Lulia. Reviewed instructional text can be used for AI-assisted teaching materials. Score analysis stays in Grades. Reader cannot save an OptionC assignment. Teachers use the school’s save control.

- Reader 1.6 opens a panel on every click. On a page it cannot use it reads nothing and offers a topic, a pasted reading, a PDF or a textbook lesson. On a tab where Chrome or a school rule keeps the panel out, it opens a page packaged in the extension with the same choices. It sends nothing new and adds no permissions.
- Reader 1.5 and later recognizes the page on a toolbar click. It distinguishes the OptionC class list, gradebook and assignment entry. While the gradebook panel waits for results, it checks for page changes for up to two minutes in that document. Closing the panel stops the check. It adds no permissions.
- Reader 1.2 also detects video players on the clicked HTTPS page. A teacher can send one clip to Create for review. The selected title, publisher, format and available public video ID travel in a separate one-use handoff. Only the designated Lulia Create tab can collect it within five minutes. No additional Chrome permissions are required.
- **activeTab** gives temporary access to the tab where the teacher clicks. **scripting** runs the code packaged in the extension in that tab.
- **storage** keeps optional column choices and temporary picker state. Saved preferences include the site origin, layout fingerprint, column positions, and score format.
- The selected names and scores go to the designated Lulia review tab after the teacher clicks **Review in Lulia**. Lulia receives the rows for preview after the teacher chooses a class. Lulia keeps scores the teacher imports. The score-table workflow uses deterministic matching. [Reader privacy policy](LULIA_READER_PRIVACY.md) · [Lulia service policy](https://lulialessonlab.com/privacy)

Teachers whose Chrome profile blocks installation can use **Gradebook → Import scores** with CSV or Excel. For support, share the Chrome version and the step that failed. Leave student names and school-report screenshots out of the request. [Contact Lulia support](mailto:bzinkan@school-pilot.net)

## OptionC grade review in Reader 1.4 and later

A teacher can confirm a class and a differently titled assignment for a single transfer. Reader checks the open form again before applying the selected scores. Existing scores require individual selection. Only the teacher saves. The bookmark continues to fill empty boxes.

The optional class preference stays in the current Chrome profile under the existing storage permission. It holds two comparison digests, a flag for a fully identified class and an expiry. The limit is 120 days or the known term end if earlier. No student data or assignment decisions are stored in the preference. On a shared profile leave Remember unchecked. Use **Fill grades → Forget all class matches on this browser** and confirm to clear class preferences without affecting score table settings.
