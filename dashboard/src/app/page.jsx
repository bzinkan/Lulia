'use client';

import { useState } from 'react';
import Image from 'next/image';
import BrandMark from '@/components/BrandMark';
import Link from 'next/link';
import { Check } from 'lucide-react';

const FEATURES = [
  {
    icon: 'book.png',
    accent: 'var(--coral)',
    title: 'Your standards',
    body: 'Choose your state or upload custom standards. Lulia keeps each class aligned to the right grade and subject.',
  },
  {
    icon: 'planner.png',
    accent: 'var(--sage)',
    title: 'Next week done',
    body: 'Approve the week, then generate lesson plans, worksheets, exit tickets, answer keys, and accommodations from one flow.',
  },
  {
    icon: 'document.png',
    accent: 'var(--teal)',
    title: 'Your teaching style',
    body: 'Upload curriculum and past materials so new lesson packs match the structure, scaffolds, and tone your classroom already uses.',
  },
];

// A sheet Lulia made (Phase 167): a visiting teacher sees what they would print before signing up. The three pictures
// are one stored grade 4 sheet drawn by the same templates that print it: the top of page 1 of the student copy, of the
// first page of answers in its key, and of page 1 in Ink saver. Replace all three together (dashboard/public/samples/).
const SAMPLE_VIEWS = [
  { id: 'student', label: 'Student copy', src: '/samples/fractions-student.webp',
    alt: 'The top of page 1 of a grade 4 math worksheet, Comparing Fractions with Unlike Denominators: a worked example, then a question with two fraction bars and a box to show work.',
    note: 'What students get: a worked example, then practice with drawings that match the numbers.' },
  { id: 'key', label: 'Answer key', src: '/samples/fractions-key.webp',
    alt: 'A page of the answer key for the same worksheet: each question with its fraction drawing and the answer written under it.',
    note: 'The answer key that comes with every sheet.' },
  { id: 'ink', label: 'Ink saver', src: '/samples/fractions-ink.webp',
    alt: 'The top of page 1 of the same worksheet in black and white, with grey shading in the fraction bars.',
    note: 'The same page in Ink saver, for a black-and-white copier.' },
];

const PROMISES = ['An answer key with every sheet', 'Prints clean in black and white', 'Worksheets, slides, quizzes and exit tickets'];

function SampleSheet() {
  const [view, setView] = useState('student');
  const shown = SAMPLE_VIEWS.find((v) => v.id === view);
  return (
    <figure className="rounded-[22px] p-3 sm:p-4 text-left" style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 12px 40px rgba(60,40,20,0.12)' }}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div role="tablist" aria-label="Views of the sample sheet" className="flex p-[3px] rounded-xl" style={{ background: 'var(--cream, #FAF6EF)', border: '1px solid var(--border, #E7E5E4)' }}>
          {SAMPLE_VIEWS.map((v) => (
            <button key={v.id} type="button" role="tab" aria-selected={view === v.id} aria-controls="sample-sheet" onClick={() => setView(v.id)}
              className="px-3 py-1.5 rounded-[9px] text-[13px] font-bold"
              style={{ background: view === v.id ? 'var(--warm-card, white)' : 'transparent', border: 'none', cursor: 'pointer',
                color: view === v.id ? 'var(--text-dark, #1C1917)' : 'var(--text-mid, #78716C)', boxShadow: view === v.id ? '0 1px 4px rgba(60,40,20,0.12)' : 'none' }}>
              {v.label}
            </button>
          ))}
        </div>
        <span className="text-[12px] font-bold px-2.5 py-1 rounded-full" style={{ background: '#E3EFE9', color: '#3E6E5B' }}>A sheet Lulia made</span>
      </div>
      <div id="sample-sheet" role="tabpanel" className="relative rounded-xl overflow-hidden" style={{ border: '1px solid var(--border, #E7E5E4)', background: 'white' }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={shown.src} alt={shown.alt} width={900} height={850} className="block w-full h-auto" />
        {/* The page goes on below: a soft edge says so. */}
        <div aria-hidden="true" className="absolute inset-x-0 bottom-0 h-10" style={{ background: 'linear-gradient(to bottom, rgba(255,255,255,0), white)' }} />
      </div>
      <figcaption className="mt-3 text-[13px] leading-snug" style={{ color: 'var(--text-mid, #78716C)' }}>
        <span className="font-bold" style={{ color: 'var(--text-dark, #1C1917)' }}>Grade 4 math, the top of the page as it prints.</span> {shown.note}
      </figcaption>
    </figure>
  );
}

export default function LandingPage() {
  return (
    <div className="cabinet-landing min-h-screen" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      {/* Top bar */}
      <header className="flex items-center justify-between px-6 md:px-10 py-5 max-w-6xl mx-auto">
        <div className="flex items-center gap-2">
          <BrandMark />
          <div>
            <div className="font-serif text-[22px] leading-none" style={{ color: 'var(--text-dark, #1C1917)' }}>
              Lulia
            </div>
            <div className="text-[10px] font-semibold tracking-wider uppercase" style={{ color: 'var(--text-light, #A8A29E)' }}>
              Lesson Lab
            </div>
          </div>
        </div>
        <Link href="/login"
          className="px-4 py-2 rounded-xl font-semibold text-[14px] transition-colors"
          style={{
            background: 'var(--warm-card, white)',
            border: '1px solid var(--border, #E7E5E4)',
            color: 'var(--text-dark, #1C1917)',
          }}>
          Sign in
        </Link>
      </header>

      {/* Hero: the words beside a sheet Lulia made (Phase 167). On a narrow screen the sheet goes under the buttons. */}
      <section className="px-6 md:px-10 max-w-6xl mx-auto pt-10 md:pt-14 pb-14 grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,460px)] gap-10 lg:gap-12 items-center">
        <div className="text-center lg:text-left">
        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl mb-6 text-[12px] font-bold"
          style={{
            background: 'var(--warm-card, white)',
            border: '1px solid var(--border, #E7E5E4)',
            color: 'var(--coral, #D86C52)',
          }}>
          <Image src="/icons/star.png" alt="" width={22} height={22} style={{ opacity: 0.9 }} />
          Personal curriculum engine for teachers
        </div>
        <h1 className="font-serif leading-tight mb-5"
          style={{ fontSize: 'clamp(32px, 6vw, 56px)', color: 'var(--text-dark, #1C1917)' }}>
          Next week&rsquo;s lessons, built from your curriculum and your style.
        </h1>
        <p className="text-[17px] md:text-[19px] mb-8 max-w-2xl mx-auto lg:mx-0 leading-relaxed"
          style={{ color: 'var(--text-mid, #78716C)' }}>
          Upload your curriculum, standards, and past materials. Lulia creates ready-to-teach lesson packs, activities, and exit tickets.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center lg:justify-start gap-3">
          <Link href="/login?mode=register"
            className="action-primary icon-hover inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl font-bold text-[15px] transition-colors">
            <Image src="/icons/star.png" alt="" width={24} height={24} className="nav-icon-img" />
            Get started free <span aria-hidden="true" className="text-[18px] leading-none">›</span>
          </Link>
          <Link href="/login"
            className="inline-flex items-center justify-center px-5 py-2.5 rounded-xl font-semibold text-[15px] transition-colors"
            style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)', color: 'var(--text-dark, #1C1917)' }}>
            Sign in
          </Link>
        </div>
        <ul className="mt-6 flex flex-col sm:flex-row sm:flex-wrap items-center justify-center lg:justify-start gap-x-5 gap-y-1.5 text-[14px] font-semibold"
          style={{ color: 'var(--text-mid, #78716C)' }}>
          {PROMISES.map((text) => (
            <li key={text} className="flex items-center gap-1.5">
              <Check className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--sage, #6BA08A)' }} aria-hidden="true" /> {text}
            </li>
          ))}
        </ul>
        </div>
        <SampleSheet />
      </section>

      {/* Features */}
      <section className="px-6 md:px-10 max-w-5xl mx-auto pb-20">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {FEATURES.map(({ icon, accent, title, body }) => (
            <div key={title} className="hover-lift icon-hover rounded-card p-6"
              style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)' }}>
              <div className="w-14 h-14 rounded-[14px] flex items-center justify-center mb-4"
                style={{ background: `color-mix(in srgb, ${accent} 12%, var(--warm-card))`, border: '1px solid var(--border, #E7E5E4)' }}>
                <Image src={`/icons/${icon}`} alt="" width={38} height={38} className="nav-icon-img" style={{ opacity: 0.95 }} />
              </div>
              <h3 className="font-serif text-[20px] mb-1.5" style={{ color: 'var(--text-dark, #1C1917)' }}>
                {title}
              </h3>
              <p className="text-[14px] leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                {body}
              </p>
            </div>
          ))}
        </div>

        {/* Closing CTA */}
        <div className="text-center mt-14">
          <h2 className="font-serif text-[26px] md:text-[30px] mb-4" style={{ color: 'var(--text-dark, #1C1917)' }}>
            Your standards. Your style. Next week ready.
          </h2>
          <Link href="/login?mode=register"
            className="action-primary icon-hover inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl font-bold text-[15px] transition-colors">
            <Image src="/icons/star.png" alt="" width={24} height={24} className="nav-icon-img" />
            Create your free account <span aria-hidden="true" className="text-[18px] leading-none">›</span>
          </Link>
        </div>
      </section>

      <footer className="px-6 py-8 text-center text-[12px]" style={{ color: 'var(--text-light, #A8A29E)' }}>
        <p>&copy; {2026} Lulia Lesson Lab. Built for teachers.</p>
        <p className="mt-2 flex justify-center gap-4">
          <Link href="/privacy" className="hover:underline">Privacy</Link>
          <Link href="/terms" className="hover:underline">Terms</Link>
        </p>
      </footer>
    </div>
  );
}
