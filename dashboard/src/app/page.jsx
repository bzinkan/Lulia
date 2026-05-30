'use client';

import Link from 'next/link';
import Image from 'next/image';
import { Sparkles, BookOpen, MapPin, Repeat, ArrowRight } from 'lucide-react';

const FEATURES = [
  {
    icon: MapPin,
    title: 'Every state, aligned',
    body: 'All 50 states’ standards plus Common Core — 1.2M+ loaded. Pick your state and everything defaults to the right framework.',
  },
  {
    icon: Sparkles,
    title: 'Generates everything',
    body: 'Lesson plans, worksheets, slides, task cards, interactive activities, live games, and videos — from one weekly plan you approve.',
  },
  {
    icon: BookOpen,
    title: 'Per-class intelligence',
    body: 'Each class keeps its own standards, curriculum, and materials so Lulia stays focused on the right grade and subject.',
  },
  {
    icon: Repeat,
    title: 'Never repeats',
    body: 'Generation history fingerprints every artifact, so your fourth-period class never gets the same worksheet twice.',
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      {/* Top bar */}
      <header className="flex items-center justify-between px-6 md:px-10 py-5 max-w-6xl mx-auto">
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 rounded-xl flex items-center justify-center font-serif text-[18px]"
            style={{ background: 'var(--coral, #D86C52)', color: 'white' }}>
            L
          </div>
          <div>
            <div className="font-serif text-[22px] leading-none" style={{ color: 'var(--text-dark, #1C1917)' }}>
              Lulia
            </div>
            <div className="text-[10px] font-semibold tracking-wider uppercase" style={{ color: 'var(--text-light, #A8A29E)' }}>
              Class Plan
            </div>
          </div>
        </div>
        <Link href="/login"
          className="text-[14px] font-semibold px-4 py-2 rounded-xl"
          style={{ color: 'var(--text-dark, #1C1917)' }}>
          Sign in
        </Link>
      </header>

      {/* Hero */}
      <section className="px-6 md:px-10 max-w-4xl mx-auto text-center pt-12 md:pt-20 pb-14">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full mb-6 text-[12px] font-semibold"
          style={{ background: 'rgba(216,108,82,0.1)', color: 'var(--coral, #D86C52)' }}>
          <Sparkles className="w-3.5 h-3.5" /> AI-powered K-12 teaching partner
        </div>
        <h1 className="font-serif leading-tight mb-5"
          style={{ fontSize: 'clamp(32px, 6vw, 56px)', color: 'var(--text-dark, #1C1917)' }}>
          Every lesson, worksheet, and assessment&nbsp;&mdash;&nbsp;standards-aligned, in minutes.
        </h1>
        <p className="text-[17px] md:text-[19px] mb-8 max-w-2xl mx-auto leading-relaxed"
          style={{ color: 'var(--text-mid, #78716C)' }}>
          Lulia turns your weekly plan into ready-to-teach materials aligned to your
          state&rsquo;s standards. Approve once; generate everything.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
          <Link href="/login?mode=register"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-bold text-[16px]"
            style={{ background: 'var(--coral, #D86C52)', color: 'white' }}>
            Get started free <ArrowRight className="w-4 h-4" />
          </Link>
          <Link href="/login"
            className="px-6 py-3 rounded-xl font-semibold text-[16px]"
            style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)', color: 'var(--text-dark, #1C1917)' }}>
            Sign in
          </Link>
        </div>
      </section>

      {/* Features */}
      <section className="px-6 md:px-10 max-w-5xl mx-auto pb-20">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {FEATURES.map(({ icon: Icon, title, body }) => (
            <div key={title} className="rounded-card p-6"
              style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)' }}>
              <div className="w-11 h-11 rounded-xl flex items-center justify-center mb-3"
                style={{ background: 'rgba(216,108,82,0.1)' }}>
                <Icon className="w-5 h-5" style={{ color: 'var(--coral, #D86C52)' }} />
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
            Ready to plan your week in minutes?
          </h2>
          <Link href="/login?mode=register"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-bold text-[16px]"
            style={{ background: 'var(--coral, #D86C52)', color: 'white' }}>
            Create your free account <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </section>

      <footer className="px-6 py-8 text-center text-[12px]" style={{ color: 'var(--text-light, #A8A29E)' }}>
        &copy; {2026} Lulia Class Plan. Built for teachers.
      </footer>
    </div>
  );
}
