'use client';
// Settings > 🟧 Lulia bookmark (Phase 116). A bookmark is a frozen copy of its code, and IXL's and HMH's pages may not load
// code from Lulia, so an update means the teacher drags it again. This is the one place that always has the newest, says
// whether this computer's is older, and what is new in it. React will not put code in an href, so it is set after drawing.
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { Check } from 'lucide-react';
import BookmarkDragHint from '@/components/bookmarks/BookmarkDragHint';
import { LULIA_BOOKMARK_NAME, bookmarkHere, keepBookmark, luliaBookmarkHref, newSince } from '@/lib/luliaBookmark.mjs';

const HERE = '/settings#bookmark';

/** A short link to the newest bookmark, in a new tab: a page that is working with HMH or IXL must not be left. */
export function NewestBookmarkLink() {
  return <Link href={HERE} target="_blank" className="font-bold underline underline-offset-2">The newest one is in Settings.</Link>;
}

/** One line for a page that was just opened by an older bookmark. */
export function OldBookmark() {
  return (
    <p role="status" className="rounded-2xl px-4 py-2.5 text-[13px]" style={{ background: '#FFF4D6', border: '1px solid #E8C877', color: '#5C4300' }}>
      There is a newer {LULIA_BOOKMARK_NAME} bookmark than the one you clicked. This one still works here.{' '}
      <Link href={HERE} target="_blank" className="font-extrabold underline underline-offset-2">Update it in Settings</Link>
    </p>
  );
}

export default function LuliaBookmark() {
  const link = useRef(null);
  const section = useRef(null);
  const [here, setHere] = useState(null);
  const [copied, setCopied] = useState('');
  useEffect(() => {
    setHere(bookmarkHere(window.localStorage));
    const heard = () => setHere(bookmarkHere(window.localStorage));      // clicked in another tab meanwhile
    window.addEventListener('storage', heard);
    if (window.location.hash === '#bookmark') section.current?.scrollIntoView({ block: 'start' });
    return () => window.removeEventListener('storage', heard);
  }, []);
  useEffect(() => { link.current?.setAttribute('href', luliaBookmarkHref(window.location.origin)); });

  function keep(value) { keepBookmark(window.localStorage, value); setHere(bookmarkHere(window.localStorage)); }
  async function copy() {
    try { await navigator.clipboard.writeText(luliaBookmarkHref(window.location.origin)); setCopied('yes'); } catch { setCopied('no'); }
  }

  const state = !here ? null : !here.onBar ? { text: 'Not set up on this computer yet', tone: '#5C4300', bg: '#FFF4D6' }
    : here.old ? { text: 'A newer one is ready', tone: '#8A2416', bg: '#FDECEA' } : { text: 'Up to date on this computer', tone: '#2F6B4F', bg: '#E6F0EC' };
  const changes = here?.old ? newSince(here.version).slice(0, 3) : [];

  return (
    <section ref={section} id="bookmark" className="mb-6 rounded-card border border-gray-200 bg-white p-6 scroll-mt-4" aria-labelledby="bookmark-heading">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id="bookmark-heading" className="font-serif text-xl text-gray-900">{LULIA_BOOKMARK_NAME} bookmark</h2>
        {state && <span role="status" className="rounded-full px-2.5 py-0.5 text-xs font-bold" style={{ background: state.bg, color: state.tone }}>{state.text}</span>}
      </div>
      <p className="mt-1 text-sm text-gray-600">
        One bookmark for IXL scores, HMH lessons and student book pages, and filling OptionC. This is always the newest one.
      </p>

      {changes.length > 0 && (
        <div className="mt-3 text-sm text-gray-700">
          <p className="font-semibold">New since yours:</p>
          <ul className="ml-5 list-disc">{changes.map((change) => <li key={change}>{change}</li>)}</ul>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <a ref={link} onClick={(e) => e.preventDefault()} draggable title="Drag me onto your bookmarks bar"
          className="inline-block cursor-grab rounded-xl px-4 py-2 text-[15px] font-extrabold" style={{ background: 'var(--coral)', color: 'white' }}>
          {LULIA_BOOKMARK_NAME}
        </a>
        <span className="text-sm text-gray-600">Press and hold it, drag it up onto your bookmarks bar, and let go.</span>
      </div>

      <ol className="mt-3 ml-5 list-decimal space-y-1 text-sm text-gray-700">
        {here?.onBar && <li>Right-click the {LULIA_BOOKMARK_NAME} that is on your bar now and choose <b>Delete</b>.</li>}
        <li>If you don&apos;t see the bar, press <b>Ctrl+Shift+B</b> (on a Mac, <b>⌘+Shift+B</b>). Then drag the orange button up onto it.</li>
        <li>Press Done, so Lulia knows this computer has it.</li>
      </ol>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <button type="button" onClick={() => keep(true)} disabled={Boolean(here?.onBar && !here.old)}
          className="inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-[13px] font-extrabold disabled:opacity-60"
          style={{ background: 'white', border: '2px solid var(--sage)', color: 'var(--text-dark)' }}>
          <Check className="h-4 w-4" style={{ color: 'var(--sage)' }} aria-hidden /> {here?.onBar && !here.old ? 'It’s on your bar' : 'Done, the new one is on my bar'}
        </button>
        <button type="button" onClick={copy} className="font-semibold text-gray-600 underline underline-offset-2">Copy it instead</button>
      </div>
      {copied === 'yes' && (
        <p role="status" className="mt-2 text-sm text-gray-700">
          Copied. To update the one on your bar without moving it: right-click it, choose <b>Edit</b>, clear the <b>URL</b> box, paste, and press <b>Save</b>.
          To add a new one: press <b>Ctrl+Shift+O</b>, choose ⋮ › <b>Add new bookmark</b>, name it {LULIA_BOOKMARK_NAME} and paste it as the URL.
        </p>
      )}
      {copied === 'no' && <p role="alert" className="mt-2 text-sm text-red-700">Your browser would not copy. Drag the orange button instead.</p>}
      {here && !here.onBar && <div className="mt-4 max-w-sm"><BookmarkDragHint name={LULIA_BOOKMARK_NAME} place="Settings" /></div>}
      <p className="mt-3 text-xs text-gray-500">
        Each computer has its own bookmarks bar. If your bookmarks sync with your Google account, the new one follows you to the others.
      </p>
    </section>
  );
}
