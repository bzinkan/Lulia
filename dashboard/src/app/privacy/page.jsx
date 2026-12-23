import LegalPage, { ContactLine, LegalList, LegalSection } from '@/components/LegalPage';

export const metadata = {
  title: 'Privacy Policy | Lulia Lesson Lab',
  description: 'What Lulia Lesson Lab collects, how it is used, and the choices you have.',
};

export default function PrivacyPage() {
  return (
    <LegalPage
      title="Privacy Policy"
      updated="December 23, 2026"
      intro="Lulia Lesson Lab helps teachers plan, make, print, scan and grade classwork. This page explains what we collect to do that, who helps us run it, and what you can do about it. We do not sell personal information, and we do not show ads."
    >
      <LegalSection title="What we collect">
        <p><strong>Your account.</strong> Your name, email address and Google account ID when you sign in with Google, plus details you give us such as your state, school, grades and subjects.</p>
        <p><strong>What you make and upload.</strong> Classes, lesson plans, worksheets, slides, calendar notes and files you add to Lulia.</p>
        <p><strong>Student information you choose to add.</strong> This can include class lists with student names and class numbers, scanned papers, handwritten answers, grades, feedback and accommodation notes. If you share an online activity, it also stores the name a student types and their answers. Students do not need Lulia accounts.</p>
        <p><strong>Technical information.</strong> Sign-in and activity times, error reports, security logs that may include an IP address, and how much AI processing your account uses.</p>
        <p><strong>Public examples.</strong> We count visits, example views, enlargements and sign-up steps. When you arrive from a TikTok link or referral, we also count visits and completed registrations from that source. A time saved in this tab connects the steps for up to 30 minutes. These counts contain no account or visitor IDs. We do not send this information to TikTok. We skip these counts when your browser signals Do Not Track or Global Privacy Control.</p>
        <p><strong>Payments.</strong> Lulia is currently free. If paid plans begin, Stripe will process payments, and we will not store your full card number.</p>
      </LegalSection>

      <LegalSection title="How we use it">
        <LegalList items={[
          'To run Lulia: sign you in, make and store your materials, read scanned papers and draft grades for you to review.',
          'To keep Lulia safe and working: prevent misuse, fix errors and monitor costs and reliability.',
          'To support you when you ask for help.',
          'To tell you about important changes to the service.',
        ]} />
        <p>We do not use student work to train AI models.</p>
      </LegalSection>

      <LegalSection title="Google sign-in">
        <p>When you continue with Google, Lulia receives only your name, email address, profile information and Google account ID. We use them to create and secure your account. Signing in does not give Lulia access to your Gmail, Drive, Calendar or Google Classroom.</p>
        <p>Lulia&apos;s use and transfer of information received from Google APIs will adhere to the <a className="underline" href="https://developers.google.com/terms/api-services-user-data-policy" target="_blank" rel="noreferrer">Google API Services User Data Policy</a>, including the Limited Use requirements.</p>
      </LegalSection>

      <LegalSection title="When you link planning materials from Google Drive">
        <p>In Settings, you can link a file or folder to a class. Lulia checks the files you link and the supported files directly inside a linked folder that Google has authorized Lulia to read. You can choose additional files in that folder and turn daily checks on or off.</p>
        <p>Lulia stores planning details such as lesson headings, dates, standards and pacing rows for your review. You decide which suggestions to add to Week Plan and which pacing changes to apply. You can remove a source or disconnect Drive in Settings.</p>
      </LegalSection>

      <LegalSection title="When you grade work from Google Classroom">
        <p>When you open Grade from Classroom, Lulia sees who is in the course and who turned in the assignment. It opens student Slides copies you choose in Google Drive. For a quiz it reads responses from a Google Form Lulia made or one you chose.</p>
        <p><strong>Automatic Slides checks.</strong> After you agree, Lulia checks graded Slides assignments hourly across all linked classes. This includes older assignments, regardless of when you graded them. Lulia checks Classroom for turn-ins and resubmissions and reads the answer boxes in copies you chose in Google Drive. This lets Lulia alert you when every question has an answer, even before a student turns in the work. These checks stay on while connected. You can unlink a course or disconnect Google in Settings.</p>
        <p>Hourly Slides checks keep a one-way code to detect changed answers. They do not save the answer text or the copies. Existing Classroom turn-in alerts can continue without reading answers while you decide whether to agree.</p>
        <p><strong>Optional quiz alerts.</strong> You can turn on hourly checks for a class for 30 days after grading. By default these checks look for Classroom turn-ins. You can also choose to check Google Forms directly for new or updated responses even if students skip Mark as done. Direct checks read only response IDs and submission times. A shared quiz can include responses from other classes. You can stop or extend checks for a quiz, turn off direct checks or turn off quiz alerts for the class.</p>
        <p>Scheduled checks track submission status, including when work was turned in and whether it was late, to show alerts on Today and Grades. They do not use AI, grade work or send scores.</p>
        <p>For slides or a Form you made yourself, Lulia also opens the file you choose and drafts the answers it needs from the file&apos;s own words, with the names on your class lists replaced by tokens; you check that key before anything is graded.</p>
        <p>The name and email address on a response are used to find the student it is from. They do not go to an AI service, and Lulia keeps only a one-way code of them, so it knows the same student on your next quiz. On slides, Lulia reads the answers students typed and does not read the cover, or any box for a name. Most answers are checked by code. An answer that needs judgment is sent to an AI service with the names on your class lists replaced by tokens. Lulia keeps the answers and the grade with the paper you review, and a link to the copy or response. It does not keep the copy or the student&apos;s Google account ID.</p>
        <p><strong>Student writing.</strong> When you press Draft feedback, Lulia reads the Google Docs you chose and sends the writing to OpenAI to draft comments. It leaves out the Doc&apos;s title and Name lines and hides the names on your class lists. It cannot catch every name or private detail a student writes. Nothing reaches a student until you press Send, which adds your comments to the student&apos;s Doc; Lulia never changes the student&apos;s words. Lulia deletes its copy of the writing within 15 days after you send, or after the draft if you never send it, and keeps the comments.</p>
        <p>Scores go to Google Classroom only when you send them, as draft grades that students see after you return the work.</p>
      </LegalSection>

      <LegalSection title="Lulia Reader and the Lulia bookmark">
        <p><strong>Checking Reader.</strong> When you open or return to the Chrome Extension page in your signed-in Lulia account, or choose Check again, the page asks if Reader is ready in this Chrome profile. Reader 1.7 and later can reply yes. This check stays in your browser. It reads no teaching page, includes no account details, student information or grades, and collects no selections. Lulia does not save the result.</p>
        <p><strong>Trying Reader.</strong> The six practice activities use fictional data and prepared answers. They do not access your clipboard or school sites, upload files, use AI or change grades.</p>
        <p><strong>Readings and lessons.</strong> On eligible pages, Reader can collect a passage you highlight or article paragraphs you check. You confirm the text and attribution before sending it to Create. Reader can also send a lesson title and identifier. These handoffs use session memory and expire after five minutes. For a PDF, choose the file in Lulia. The service extracts text for preview and uses the pages you confirm. Lulia can send reviewed instructional material to its AI providers and save it with your drafts and class materials. Share only material you are allowed to use and remove student details.</p>
        <p><strong>Score review.</strong> You can see matched scores below a cutoff you choose without importing grades. This review uses rules in Grades. To make reteaching practice, confirm the skill in your own words. Lulia sends that topic and class learning context for generation. Student names and individual scores stay out of this request.</p>
        <p><strong>Video materials.</strong> On a video page, clicking Reader checks for players and video metadata. Choosing a format sends the selected title, publisher, format and available public video ID to a single Lulia Create tab. The transfer uses browser session memory and can be collected once within five minutes. You can choose to search by public title and publisher, use a supported video or describe a topic yourself. Lulia can use search and AI providers to find public matches, analyze a selected public video or captions and generate materials. Lulia saves the material and supporting sources with your class.</p>
        <p>Click Lulia Reader or the bookmark on a supported school page to use it with your Lulia account. The extension uses temporary access to the tab you click to run the packaged reader. Lulia can remember setup and matching choices in your browser.</p>
        <p><strong>IXL Score Grid.</strong> Your grid opens in Lulia in your browser, where names are matched to the class you choose. When you add scores, Lulia saves the chosen skills, roster-linked scores, question counts, time spent and grading rule in that class. Score imports use no AI.</p>
        <p><strong>HMH Ed.</strong> Lulia keeps lesson titles and links, standards, I Can statements and descriptions of available materials for your class. If you choose to import page references in the Student eBook, Lulia reads the table of contents in your browser and saves lesson page references. When calendar lessons need a match, Lulia may send instructional titles and calendar text with roster names removed to an AI service to suggest matches. You choose which matches to keep.</p>
        <p><strong>Score reports.</strong> Reader checks report headings and may sample possible scores locally in the tab you click. When you choose a score activity, Reader checks visible scores locally and shows a sample for one assignment. You can correct the selection or use an exported file. Review in Lulia opens those selected rows in your Lulia tab. When you choose a class and request a preview, Lulia matches the names to your roster. Confirming the import saves the grades you chose. If you remember the columns, Chrome saves the layout preference on this browser. The handoff keeps the selected names and scores in memory.</p>
        <p><strong>OptionC gradebook import.</strong> The reader brings student names, assignment headings and scores into your Lulia tab. When you choose a Lulia class and review scores, the dashboard sends the grade file to Lulia to prepare that review. Lulia saves the selected scores when you confirm the import.</p>
        <p><strong>OptionC Fill.</strong> In the Lulia Reader extension, you paste the score list yourself. If you use the bookmark on a supported OptionC assignment page, Chrome may ask for permission to read your clipboard and prefill the list. The bookmark uses text only when it begins with Lulia&apos;s score header. You can always paste the list yourself. The bookmark fills empty Points boxes. In Reader 1.4 and later you can also confirm different class and assignment names and select existing scores individually for replacement. You review the form and press Save Grades yourself. If you ask Lulia to check a spelling, the OptionC page sends names to your Lulia tab. Confirming a spelling updates your Lulia class list.</p>
        <p><strong>Remembering an OptionC class.</strong> If you opt in, Reader keeps comparison codes for the Lulia class and OptionC site, school, term, section and available account and year details in this Chrome profile. The preference excludes assignments, student names and grades. It expires after at most 120 days or at a known earlier term end. You can forget a match or clear all class matches in Fill grades.</p>
        <p>Lulia Reader uses the data above to deliver these features. Its use and transfer of information complies with the <a className="underline" href="https://developer.chrome.com/docs/webstore/program-policies/limited-use" target="_blank" rel="noreferrer">Chrome Web Store Limited Use requirements</a>.</p>
      </LegalSection>

      <LegalSection title="Lulia for Chrome">
        <p>Lulia for Chrome keeps the connection to your selected class in Chrome session storage. Lulia records the task type, outcome and provider usage to show you task costs and credits.</p>
        <p>Our use and transfer of data obtained through Lulia for Chrome complies with the <a className="underline" href="https://developer.chrome.com/docs/webstore/program-policies/limited-use" target="_blank" rel="noreferrer">Chrome Web Store User Data Policy’s Limited Use requirements</a>.</p>
        <p>When you start Work on this tab, Lulia sends your command, filtered labels and options from visible page controls, any reviewed passage, and the actions and outcomes from recent steps to OpenAI to plan the next step. A recipient choice stays in Chrome. Lulia saves the site, outcome and instructional follow-up with your class so you can use it later. The extension shows a preview before submitting a change.</p>
        <p>When you use Lulia for Chrome, you choose the teaching tab and Lulia class. The extension lets you review and edit a resource passage before sharing it. Your command, the instructional text you approve and any reviewed class totals can go to OpenAI to plan the task. If you make material in Create, Lulia stores the material and its instructional context.</p>
        <p>IXL and Quill CSVs are processed on your device. You choose the class totals to use. When you save individual practice, Lulia stores the selected roster student, teaching tool, instructional skill, practice reference and whether you confirmed applying it. A question about a student can use their saved practice target with a student token in place of their name. Saving a recommendation to Today stores its class-level evidence.</p>
        <p>When you save an IXL class growth report, Lulia keeps the reporting period, reviewed skill counts, each roster student’s selected skill, SmartScore and practice goal, and which students need more evidence. If you include MAP Growth, the report also keeps the selected assessment, term and matched RIT scores and dates. The source files stay in your browser. Class worksheet requests can use skill counts covering at least five scored learners. Individual RIT scores stay out of model requests.</p>
        <p>On supported teaching sites, you review the student and activity in Chrome before an assignment is submitted. Lulia receives the instructional activity and verification status. You can opt in to suggestions based on work you do through Lulia for a class. Lulia then remembers the teaching tool, kind of activity and day, including the hostname for verified site assignments. Turning off suggestions deletes this activity history and keeps your saved plans.</p>
        <p>If you ask Lulia to send material to Classroom, you can review its course, recipients, dates and student copy before confirming publication.</p>
      </LegalSection>

      <LegalSection title="AI and student names">
        <p>Lulia uses AI services to write materials, check them, read scanned answers and answer your questions. Before a scanned page goes to an AI service, Lulia covers the code strip, the blank space above the first line and the Name lines it knows of, on every page.</p>
        <p>If a paper has no Lulia code, Lulia may use Amazon Textract in its own Amazon Web Services account to read a small picture of the name line. Amazon is set not to keep the picture or use it to improve its services. Lulia does not send the picture or the name it reads to OpenAI or Google’s AI services. Lulia&apos;s own code compares what was read with your class lists, names the paper only when one student fits, shows you the picture beside the name so you can change it, and asks you when it is not sure. The picture is shown only to you and is deleted after two weeks.</p>
        <p>When you ask Lulia about your class, student names are replaced with class-number tokens before the question is sent. When you ask Lulia to suggest a report comment, it sends that student’s grades for the term, the standards and what they had trouble with, and calls the student STUDENT. Lulia puts the first name in when the comment comes back.</p>
        <p>When you press Draft comments on a marked stack, Lulia sends each question, its answer key, the answer a student wrote and the mark it got, with that student&apos;s name taken out and any other name on your class lists replaced by a token. Nothing is drafted unless you press it, and you read and can change or clear every comment.</p>
        <p>When you bring your own worksheet, Lulia sends the blank pages, and its answer key if you add one, to an AI service to read the questions and write the key. Please use a blank copy. If you have no blank copy, Lulia can take the blank worksheet from a scanned stack of the class’s copies. Its own code keeps only the print that most of the copies share, so what one student wrote, their name included, is not on it, and only that page is sent to be read. You check it before anything is graded.</p>
        <p>When you add IXL scores, Lulia reads your IXL Score Grid in your own browser and matches the names to your class list there. Individual IXL scores stay out of AI requests. You can use reviewed class totals in a planning request. When Lulia plans a day with an HMH lesson, its title and I Can statement can be included in the planning request.</p>
        <p>These protections cannot catch everything. A student might write a name somewhere else on a page, and anything you type into a chat box or topic is sent to an AI service. Please do not type student names or other private student details into those boxes.</p>
      </LegalSection>

      <LegalSection title="Who helps us run Lulia">
        <p>We share information with these providers only as needed to run the service.</p>
        <LegalList items={[
          'Amazon Web Services provides hosting, databases, file storage, search and speech features. Amazon Textract can read the name line on papers without a Lulia code.',
          'OpenAI helps write and check materials, create and edit illustrations, describe images selected for indexing, read scanned answers, answer questions, suggest comments on report cards and marked papers, and draft feedback on student writing.',
          'Google provides sign-in, web fonts and optional connections to Google services. Gemini can help analyze video sources for lessons.',
          'Stripe would process payments if paid plans begin.',
        ]} />
        <p>We may also disclose information if the law requires it, or to protect the safety of people or the service.</p>
      </LegalSection>

      <LegalSection title="Teachers and student privacy">
        <p>You decide what student information to put in Lulia. Please follow your school&apos;s rules and any laws that apply to you before adding it. Lulia is built for adult educators and is not meant to be used directly by children, apart from online activities a teacher shares with their class.</p>
      </LegalSection>

      <LegalSection title="How long we keep it and how it is protected">
        <p>We keep your information while your account is open. A picture of a scanned page whose code Lulia could not read is deleted from our active systems after two weeks, and so is student writing Lulia read to draft feedback. If you ask us to delete your account, we will delete your information from our active systems, and remaining copies will be removed as our backups expire, unless we must keep something by law.</p>
        <p>Information is encrypted in transit and when stored, and access is limited. No system is perfectly secure, so please tell us right away if you think your account has been misused.</p>
      </LegalSection>

      <LegalSection title="Your choices">
        <p>You can ask us to show you, correct, export or delete your information. Depending on where you live, you may have other privacy rights. A parent or student with a request about student information should usually contact the teacher or school first, and we will work with them.</p>
      </LegalSection>

      <LegalSection title="Changes and contact">
        <p>If we make an important change to this policy, we will update this page and tell you in Lulia or by email.</p>
        <p>Questions or requests: <ContactLine />.</p>
      </LegalSection>
    </LegalPage>
  );
}
