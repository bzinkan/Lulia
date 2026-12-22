import Image from 'next/image';
import Link from 'next/link';
import { Plus } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import SampleSheet, { SignUp } from './SampleSheet';
import styles from './page.module.css';

export const metadata = {
  title: 'Lulia Lesson Lab | Lesson planning for teachers',
  description: 'Plan lessons, create worksheets and scan papers for grading. Review Lulia’s suggested grades before you approve them.',
};

const steps = [
  {
    icon: 'materials.svg',
    title: 'Use your curriculum',
    text: 'Choose a topic, add your standards or bring in a pacing guide you already use.',
  },
  {
    icon: 'chalkboard.svg',
    title: 'Plan the week',
    text: 'Review each day’s lesson. Move a topic or spend longer on a tricky skill.',
  },
  {
    icon: 'worksheet.svg',
    title: 'Make it yours',
    text: 'Edit a question, add a worked example or make a shorter version before you print.',
  },
];

const questions = [
  ['Is Lulia free to use?', 'Yes. Lulia is currently free for teachers. If we introduce paid plans, you can choose whether to subscribe.'],
  ['Can I make just one worksheet?', 'Yes. Open Create, choose Worksheet and describe your topic. You can skip the weekly plan.'],
  ['Can I adapt a lesson for different learners?', 'Yes. You can change the reading level, add hints or reduce the number of questions. Each version keeps the same layout.'],
  ['Do my students need accounts?', 'No. You can print materials for your class or share an online activity without asking students to create Lulia accounts.'],
];

export default function LandingPage() {
  return (
    <div className={styles.home} id="top">
      <header className={styles.wrap}>
        <div className={styles.bar}>
          <Link className={styles.logo} href="#top">
            <BrandMark />
            <span>Lulia <small>Lesson Lab</small></span>
          </Link>
          <nav className={styles.nav} aria-label="On this page">
            <Link href="#sample">Sample lessons</Link>
            <Link href="#how-it-works">How it works</Link>
            <Link href="#faq">FAQ</Link>
          </nav>
          <Link className={styles.signIn} href="/login">Sign in</Link>
        </div>
      </header>

      <main>
        <section className={`${styles.wrap} ${styles.hero}`} aria-labelledby="intro">
          <div className={styles.intro}>
            <h1 id="intro">Plan your week.<br />Teach <span>your way.
              <svg viewBox="0 0 330 23" preserveAspectRatio="none" aria-hidden="true">
                <path d="M4 15Q130 -9 310 9Q332 12 325 17Q214 6 83 17L10 22Q-3 22 4 15Z" fill="#efb549" />
                <path d="M65 20Q205 5 320 20" stroke="#efb549" strokeWidth="3" fill="none" strokeLinecap="round" />
              </svg>
            </span></h1>
            <p>Turn a topic or pacing guide into a week of lessons. Edit the worksheets, teach from slides and check what stuck with an exit ticket.</p>
            <SignUp className={`action-primary ${styles.button}`} />
            <a className={styles.try} href="#sample">Explore a lesson by grade</a>
          </div>
          <SampleSheet />
        </section>

        <section id="how-it-works" aria-labelledby="steps-title" className={styles.process}>
          <div className={`${styles.wrap} ${styles.walkthrough}`}>
            <Image className={styles.art} src="/classroom-desk.svg" width={700} height={560} alt="" />
            <div>
              <h2 id="steps-title">How it works</h2>
              <ol className={styles.steps}>
                {steps.map(({ icon, title, text }) => (
                  <li key={title}>
                    <Image src={`/icons/${icon}`} alt="" width={54} height={54} />
                    <div>
                      <h3>{title}</h3>
                      <p>{text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        <section className={`${styles.wrap} ${styles.faq}`} id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">Frequently asked questions</h2>
          <div>
            {questions.map(([question, answer]) => (
              <details key={question}>
                <summary>{question}<Plus size={20} aria-hidden="true" /></summary>
                <p>{answer}</p>
              </details>
            ))}
          </div>
        </section>

        <section className={styles.closing}>
          <h2>What are you teaching next?</h2>
          <SignUp className={`action-primary ${styles.button}`} />
        </section>
      </main>

      <footer className={`${styles.wrap} ${styles.footer}`}>
        <span>© 2026 Lulia Lesson Lab</span>
        <Link href="/privacy">Privacy</Link>
        <Link href="/terms">Terms</Link>
      </footer>
    </div>
  );
}
