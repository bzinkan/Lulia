# From a YouTube video to a Lulia question deck

## Brisk’s published teacher workflow

Brisk’s example starts with a teacher who has chosen a YouTube video. From the extension, the teacher selects a presentation and can set the grade, slide count, language, images and theme. Brisk opens Google Slides and builds an editable deck. Its guide explicitly suggests asking for a reflection question per slide or a closing quiz. The guide describes the user experience. The source-extraction algorithm and internal prompts are undocumented there. [Brisk’s walkthrough](https://www.briskteaching.com/post/how-to-turn-a-youtube-video-into-a-google-slides-presentation-with-ai-for-free)

Brisk separately describes Boost, a student-facing activity where the teacher picks an objective, reviews the content and assigns the activity. It can adapt to a student's answers. Lulia's brief here is a presentation a teacher can project and discuss at the pace of the class. [Brisk FAQ](https://www.briskteaching.com/faq)

## Design choices

| Classroom need | Lulia’s approach |
| --- | --- |
| Find a suitable video | Start with one command and the selected class grade. Show work in progress and return the specific title and full watch URL. |
| Discuss the example the class saw | Bind questions and teacher answers to checked evidence from the selected video. Keep a source reference for the teacher. |
| Make slides immediately or later | After video discovery, offer another video, a worksheet or teaching slides. Wait for the teacher’s choice before saving a native presentation in the Lulia class. |
| Present at the teacher’s pace | A teacher advances slides and discusses the questions. A normal link opens YouTube. |
| Keep the browser workspace predictable | Navigate the original attached YouTube tab if it is still on the requested page. Open the saved deck in the paired Lulia tab. |

Use Lulia’s own renderer, prompts and visual design. Generate original teaching material from checked evidence. Revisit the design if it expands to reproducing video frames as slides, timed overlays, collecting answers inside the player, or a new assessment-generation algorithm.

## Preliminary U.S. patent review

Public searches included Brisk Teaching, Brisk Labs Corp., Arman Jaffer, and functional searches for video-to-presentation conversion and generation of questions from educational content. The following records are leads for a claims review across vendors.

| Record | Why it merits review |
| --- | --- |
| [US 2024/0211681 A1, Generating electronic documents from video](https://patents.google.com/patent/US20240211681A1/en) | This published application describes identifying keyframes using a transcript, classifying presentation frames separately from ordinary frames, and grouping frames by topic to make a document. Lulia uses checked instructional text as the deck input. Review the family if frame-based reconstruction is proposed. |
| [US 10,453,354 B2, Automatically generated flash cards, claim 1](https://patents.google.com/patent/US10453354B2/en#claims) | This issued claim includes separate thresholds for scoring sentences and phrases, omission of the selected phrase to produce an assessment question, and presentation through a student interface. Lulia authors questions for a teacher-led deck. Revisit this family if scored phrase deletion or automatic delivery of student flash cards is proposed. |

**Commercial clearance remains open.** Counsel can compare the shipped feature with relevant claims and verify continuations, prosecution histories, current legal status and coverage in each intended market. A search by vendor name or feature keyword has limited coverage. The U.S. was the starting market for this review. [WIPO’s freedom-to-operate guidance](https://www.wipo.int/en/web/patentscope/db/glossary) · [USPTO Patent Center](https://patentcenter.uspto.gov/) · [USPTO maintenance fees](https://fees.uspto.gov/MaintenanceFees)
