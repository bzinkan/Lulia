'use client';

import Image from 'next/image';
import Link from 'next/link';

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
  {
    icon: 'lightbulb.png',
    accent: 'var(--mustard)',
    title: 'Reteach loop',
    body: 'Grades and exit tickets feed class intelligence, helping Lulia spot misconceptions and prepare tomorrow’s reteach materials.',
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

      {/* Hero */}
      <section className="px-6 md:px-10 max-w-4xl mx-auto text-center pt-12 md:pt-20 pb-14">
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
        <p className="text-[17px] md:text-[19px] mb-8 max-w-2xl mx-auto leading-relaxed"
          style={{ color: 'var(--text-mid, #78716C)' }}>
          Upload your curriculum, standards, and past materials. Lulia creates ready-to-teach lesson packs, activities, exit tickets, and reteach materials.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
          <Link href="/login?mode=register"
            className="icon-hover inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl font-bold text-[15px] transition-colors"
            style={{ background: 'var(--coral, #D86C52)', color: 'white' }}>
            <Image src="/icons/star.png" alt="" width={24} height={24} className="nav-icon-img" />
            Get started free <span aria-hidden="true" className="text-[18px] leading-none">›</span>
          </Link>
          <Link href="/login"
            className="inline-flex items-center justify-center px-5 py-2.5 rounded-xl font-semibold text-[15px] transition-colors"
            style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)', color: 'var(--text-dark, #1C1917)' }}>
            Sign in
          </Link>
        </div>
      </section>

      {/* Features */}
      <section className="px-6 md:px-10 max-w-5xl mx-auto pb-20">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {FEATURES.map(({ icon, accent, title, body }) => (
            <div key={title} className="hover-lift icon-hover rounded-card p-6"
              style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)' }}>
              <div className="w-14 h-14 rounded-[14px] flex items-center justify-center mb-4"
                style={{ background: `${accent}14`, border: '1px solid var(--border, #E7E5E4)' }}>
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
            className="icon-hover inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl font-bold text-[15px] transition-colors"
            style={{ background: 'var(--coral, #D86C52)', color: 'white' }}>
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
