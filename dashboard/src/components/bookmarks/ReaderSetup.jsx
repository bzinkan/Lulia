'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ChevronDown, ExternalLink } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import LuliaBookmark from './LuliaBookmark';

const guide = '/chrome-extension';

// Keep the source tab open during imports. Only the guide can check the
// installed Reader, offer the Store link or show the mobile install steps.
export function ReaderGuideLink({ children = 'Lulia Reader' }) {
  return (
    <Link href={guide} target="_blank" rel="noopener"
      className="inline-flex items-center gap-1.5 font-bold text-[var(--action-terracotta)] underline underline-offset-4">
      {children}<ExternalLink size={14} aria-hidden="true" /><span className="sr-only"> (opens in a new tab)</span>
    </Link>
  );
}

export function ReaderHelp({ children }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-5 gap-y-2 text-[13px] text-[var(--text-mid)]">
      <ReaderGuideLink>Lulia Reader setup</ReaderGuideLink>
      <details>
        <summary className="cursor-pointer font-semibold">School blocks extensions?</summary>
        <div className="mt-2 max-w-xl space-y-2">
          {children}
          <p>If your school allows it, use the{' '}
            <Link className="font-bold underline underline-offset-2" href="/settings#bookmark" target="_blank" rel="noopener">
              Lulia bookmark in Settings<span className="sr-only"> (opens in a new tab)</span>
            </Link>.
          </p>
        </div>
      </details>
    </div>
  );
}

export default function ReaderSetup() {
  const fallback = useRef(null);
  const [open, setOpen] = useState(false);

  // Links in older bookmarks and live import tabs still point at this fragment.
  // Neither an old bookmark nor a saved site preference is a reason to show it.
  useEffect(() => {
    function followLink() {
      if (window.location.hash === '#bookmark') {
        setOpen(true);
        fallback.current?.scrollIntoView({ block: 'start' });
      }
    }
    followLink();
    window.addEventListener('hashchange', followLink);
    return () => window.removeEventListener('hashchange', followLink);
  }, []);

  return (
    <section className="mb-6 rounded-card border border-[var(--border)] bg-white p-5 sm:p-6" aria-labelledby="reader-heading">
      <div className="flex items-center gap-3">
        <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--warm-bg)]"><BrandMark /></span>
        <div>
          <h2 id="reader-heading" className="font-serif text-xl text-[var(--text-dark)]">Lulia Reader</h2>
          <p className="text-sm text-[var(--text-mid)]">Chrome extension</p>
        </div>
      </div>
      <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[var(--text-dark)]">
        Turn videos, readings and lessons into class activities. Import scores, find skills to reteach
        and review grades before you save them in OptionC.
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3 text-sm font-bold">
        <Link href={guide} className="action-primary rounded-xl px-4 py-3">Check setup or install Reader</Link>
        <Link href={guide + '#try-reader'} className="text-[var(--action-terracotta)] underline underline-offset-4">
          Try the six demos
        </Link>
      </div>
      <div id="bookmark" ref={fallback} className="mt-5 scroll-mt-20 border-t border-[var(--border)] pt-3">
        <button type="button" className="flex w-full items-center justify-between gap-2 py-1.5 text-left text-sm font-semibold text-[var(--text-mid)]"
          aria-expanded={open} aria-controls="school-access" onClick={() => setOpen(value => !value)}>
          Can’t install extensions at your school?
          <ChevronDown size={18} className={open ? 'rotate-180' : ''} aria-hidden="true" />
        </button>
        <div id="school-access" hidden={!open}>
          {open && <>
            <p className="mt-2 text-sm text-[var(--text-mid)]">
              <Link className="font-semibold underline" href={guide + '#setup-help'}>Get school setup help</Link>.
              If your school permits bookmarks that run code, you can use the alternative below.
            </p>
            <LuliaBookmark />
          </>}
        </div>
      </div>
    </section>
  );
}
