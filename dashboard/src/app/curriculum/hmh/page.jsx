'use client';
// Add from HMH (Phase 106). The one 🟧 Lulia bookmark, clicked on an HMH Ed program's Discover page, hands this page
// the module's lessons (number, title, HMH link); clicked on a lesson's page, that lesson's I Can line and the Ohio
// standards HMH aligns it to. This page keeps them for the class the teacher chooses, and Lulia gives each lesson in
// the class's calendar its HMH link, standards and I Can (class_textbook.enrich_units). No model, nothing from HMH
// beyond what the bookmark read, and no student data.
import { Suspense, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowLeft, BookOpen, Check, ExternalLink, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import BookmarkDragHint from '@/components/bookmarks/BookmarkDragHint';
import { useClassContext } from '@/components/ClassContext';
import { LULIA_BOOKMARK_NAME, LULIA_BOOKMARK_READY, LULIA_BOOKMARK_VERSION, luliaBookmarkHref } from '@/lib/luliaBookmark.mjs';
import {
  HMH_DISCOVER_URL, HMH_ORIGIN, READING, READY, classMemoryKey, classesForProgram, lessonPlace, readHmh,
} from '@/lib/hmhContents.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };
const VERSION_KEY = 'lulia.bookmark.version';

function plain(error) {
  const text = String(error?.message || '').replace(/^API \d+: /, '');
  try { const body = JSON.parse(text); return body.error || body.detail || "Lulia couldn't save that."; } catch { return text || "Lulia couldn't save that."; }
}

function Setup() {
  const link = useRef(null);
  const [ready, setReady] = useState(true);
  const [old, setOld] = useState(false);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    try {
      const has = window.localStorage.getItem(LULIA_BOOKMARK_READY) === '1';
      const version = Number(window.localStorage.getItem(VERSION_KEY) || 1);
      setReady(has && version >= LULIA_BOOKMARK_VERSION);
      setOld(has && version < LULIA_BOOKMARK_VERSION);
    } catch { setReady(false); }
  }, []);
  useEffect(() => { link.current?.setAttribute('href', luliaBookmarkHref(window.location.origin)); }, [ready]);
  const keep = (value) => {
    setReady(value); setOld(false);
    try {
      window.localStorage.setItem(LULIA_BOOKMARK_READY, value ? '1' : '0');
      window.localStorage.setItem(VERSION_KEY, String(value ? LULIA_BOOKMARK_VERSION : 0));
    } catch { /* private mode */ }
  };
  async function copy() {
    try { await navigator.clipboard.writeText(luliaBookmarkHref(window.location.origin)); setCopied(true); } catch { setCopied(false); }
  }
  return (
    <div className="rounded-2xl p-5 space-y-4" style={card}>
      {!ready && <BookmarkDragHint name={LULIA_BOOKMARK_NAME} place="your HMH lesson" />}
      <ol className="list-decimal ml-5 space-y-3 text-[14px]" style={{ color: 'var(--text-mid)' }}>
        {!ready && (
          <li>
            <b style={{ color: 'var(--text-dark)' }}>{old ? 'Once more:' : 'Once:'}</b>{' '}
            {old ? 'your 🟧 Lulia bookmark is from before it could read HMH. Right-click it on your bar, choose Delete, then drag this one up.'
              : 'show your bookmarks bar (Ctrl+Shift+B), then drag this button up onto it.'}{' '}
            <a ref={link} onClick={(e) => e.preventDefault()} draggable
              className="inline-block px-2.5 py-1 rounded-lg text-[13px] font-extrabold cursor-grab align-middle"
              style={{ background: 'var(--coral)', color: 'white' }}>{LULIA_BOOKMARK_NAME}</a>
            <span className="block text-[12px] mt-1" style={{ color: 'var(--text-light)' }}>
              The same bookmark adds IXL scores and fills OptionC. Dragging does not work?{' '}
              <button type="button" onClick={copy} className="font-bold underline">Copy the bookmark</button>
              {copied ? <>, then press Ctrl+Shift+O, choose ⋮ › Add new bookmark, name it {LULIA_BOOKMARK_NAME} and paste it as the URL.</> : '.'}
            </span>
            <button type="button" onClick={() => keep(true)}
              className="mt-2.5 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-[13px] font-extrabold"
              style={{ background: 'white', border: '2px solid var(--sage)', color: 'var(--text-dark)' }}>
              <Check className="w-4 h-4" style={{ color: 'var(--sage)' }} /> Done, it&apos;s on my bar
            </button>
          </li>
        )}
        <li>
          Open HMH Ed the way you usually do (through Clever), then{' '}
          <a href={HMH_DISCOVER_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-extrabold"
            style={{ color: 'var(--coral)' }}>
            Discover <ExternalLink className="w-3.5 h-3.5" />
          </a>
          . Choose your program and a module (in Science, a discipline), and click <b>{LULIA_BOOKMARK_NAME}</b>: Lulia gets its
          lessons.
        </li>
        <li>
          For a lesson&apos;s <b>I Can</b> and its <b>Ohio standards</b>, open the lesson in HMH and click <b>{LULIA_BOOKMARK_NAME}</b> again.
          Lulia reads only titles, numbers, links, the I Can line and standard codes, never HMH&apos;s lessons or student pages.
        </li>
      </ol>
      {ready && (
        <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
          The bookmark is on your bar on this computer.{' '}
          <button type="button" onClick={() => keep(false)} className="font-bold underline">Set it up again</button>
        </p>
      )}
    </div>
  );
}

function Chip({ code, faint = false }) {
  return (
    <span className="inline-block rounded-md px-1.5 py-0.5 text-[11.5px] font-bold mr-1 mb-1"
      style={faint ? { background: 'white', border: '1px solid var(--border)', color: 'var(--text-light)' }
        : { background: '#E6F0EC', color: 'var(--text-dark)' }}>{code}</span>
  );
}

/** Opens a lesson in the HMH tab that opened this window, where the teacher is signed in (HMH keeps a sign-in to its tab). */
function openInHmh(url) {
  try {
    if (window.opener && !window.opener.closed) { window.opener.location.href = url; window.opener.focus?.(); return true; }
  } catch { /* the HMH tab went away */ }
  window.open(url, '_blank', 'noopener');
  return false;
}

function Saved({ data, onOpened }) {
  const groups = [];
  for (const lesson of data.lessons) {
    const key = `${lesson.program_name}|${lesson.unit_label}|${lesson.unit_name}`;
    let group = groups.find((g) => g.key === key);
    if (!group) { group = { key, program: lesson.program_name, unit: [lesson.unit_label, lesson.unit_name].filter(Boolean).join(': '), lessons: [] }; groups.push(group); }
    group.lessons.push(lesson);
  }
  return (
    <div className="space-y-3">
      <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
        {data.pacing.lessons
          ? <><b style={{ color: 'var(--text-dark)' }}>{data.pacing.matched} of your {data.pacing.lessons} calendar lessons</b> now carry their HMH lesson.
            {' '}Next Week uses their standards and I Can wherever your calendar has none of its own.</>
          : <>This class has no lesson calendar yet, so Next Week cannot use these lessons yet. Add your pacing calendar on Curriculum.</>}
      </p>
      {groups.map((group) => (
        <div key={group.key} className="rounded-2xl p-4" style={card}>
          <p className="text-[12px] font-bold" style={{ color: 'var(--text-light)' }}>{group.program}</p>
          <h3 className="font-serif text-[18px] mb-2" style={{ color: 'var(--text-dark)' }}>{group.unit || 'Lessons'}</h3>
          <ul className="space-y-2.5">
            {group.lessons.map((lesson) => (
              <li key={lesson.lesson_ref} className="text-[13.5px]">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-extrabold" style={{ color: 'var(--text-dark)' }}>{lesson.lesson_label || 'Lesson'}</span>
                  <span style={{ color: 'var(--text-dark)' }}>{lesson.title}</span>
                  <button type="button" onClick={() => onOpened(openInHmh(lesson.hmh_url), lesson)}
                    className="inline-flex items-center gap-1 text-[12px] font-bold" style={{ color: 'var(--coral)' }}>
                    {lesson.standards_read ? 'Open in HMH' : 'Get its standards in HMH'} <ExternalLink className="w-3 h-3" />
                  </button>
                </div>
                {lesson.i_can && <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{lesson.i_can}</p>}
                {lesson.standards_read && (
                  <div className="mt-1">
                    {lesson.target_standards.map((code) => <Chip key={code} code={code} />)}
                    {lesson.review_standards.map((code) => <Chip key={code} code={code} faint />)}
                    {!lesson.target_standards.length && !lesson.review_standards.length && (
                      <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>HMH lists no standards Lulia knows for this class.</span>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function AddFromHmh() {
  const params = useSearchParams();
  const { classes, activeClassId } = useClassContext();
  const [reading, setReading] = useState(null);
  const [classId, setClassId] = useState(null);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [said, setSaid] = useState('');
  const [opened, setOpened] = useState('');

  useEffect(() => {
    const asked = params.get('class');
    const owned = (classes || []).map((c) => c.class_id);
    setClassId((current) => current || (asked && owned.includes(asked) ? asked : activeClassId) || null);
  }, [params, classes, activeClassId]);

  // The bookmark opened this window: say ready to HMH's page, which then hands over its reading, once.
  useEffect(() => {
    try { window.name = 'lulia-hmh'; } catch { /* ignore */ }
    function hear(e) {
      if (!HMH_ORIGIN.test(e.origin) || e.source !== window.opener || e.data?.type !== READING) return;
      const clean = readHmh(e.data.reading);
      if (clean) { setReading(clean); setError(''); setSaid(''); } else setError('What came from HMH was not a page Lulia can read.');
    }
    window.addEventListener('message', hear);
    if (window.opener) window.opener.postMessage({ type: READY }, '*');
    return () => window.removeEventListener('message', hear);
  }, []);

  useEffect(() => {
    if (!classId) return;
    setData(null);
    apiFetch(`/api/v1/textbook/classes/${classId}`).then(setData).catch((e) => setError(plain(e)));
  }, [classId]);

  // A reading goes to the class this program was saved to before on this computer, else the one class it fits.
  const fits = reading ? classesForProgram(reading.program.name, classes) : [];
  const remembered = (() => {
    if (!reading) return null;
    try { const id = window.localStorage.getItem(classMemoryKey(reading.program.id)); return (classes || []).some((c) => c.class_id === id) ? id : null; } catch { return null; }
  })();
  const target = remembered || (fits.length === 1 ? fits[0].class_id : null);

  async function save(toClass) {
    if (!reading || !toClass || busy) return;
    setBusy(true); setError('');
    try {
      const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/hmh`, { method: 'PUT', body: JSON.stringify({ reading }) });
      try { window.localStorage.setItem(classMemoryKey(reading.program.id), toClass); } catch { /* private mode */ }
      const name = (classes || []).find((c) => c.class_id === toClass)?.name || 'your class';
      if (result.lesson) {
        const l = result.lesson;
        const codes = [...l.target_standards, ...l.review_standards];
        setSaid(`Saved ${[reading.lesson.unit_label, reading.lesson.label].filter(Boolean).join(', ')} to ${name}: `
          + (codes.length ? `${codes.length} standard${codes.length === 1 ? '' : 's'}` : (l.standards_shown ? 'none of its standards are ones Lulia knows for this class' : 'HMH showed no standards'))
          + (l.i_can ? ' and its I Can.' : '.')
          + (l.unknown_standards.length ? ` Left out: ${l.unknown_standards.join(', ')}.` : ''));
      } else {
        setSaid(`Saved ${result.saved} lessons of ${reading.lessons[0]?.unit_label || reading.program.name} to ${name}.`);
      }
      setClassId(toClass);
      setData({ lessons: result.lessons, pacing: result.pacing });
      setReading(null);
    } catch (e) {
      setError(plain(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { if (reading && target) save(target); }, [reading, target]); // eslint-disable-line react-hooks/exhaustive-deps

  const className = (id) => (classes || []).find((c) => c.class_id === id)?.name;
  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <Link href="/curriculum" className="inline-flex items-center gap-1 text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> Curriculum
      </Link>
      <div className="flex items-center gap-2.5">
        <BookOpen className="w-6 h-6" style={{ color: 'var(--coral)' }} />
        <h1 className="font-serif text-[28px]" style={{ color: 'var(--text-dark)' }}>Add from HMH</h1>
      </div>
      <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
        Your HMH lessons in Lulia: each lesson&apos;s HMH link, its I Can and the Ohio standards HMH gives it, on the matching day
        of your calendar. Every sheet Lulia makes for that day then carries those standards.
      </p>

      {reading && !target && (
        <div className="rounded-2xl p-4 space-y-2" style={card}>
          <p className="text-[14px]" style={{ color: 'var(--text-dark)' }}>
            From HMH: <b>{reading.program.name}</b>
            {reading.lesson ? <>, {lessonPlace(reading.lesson)}: {reading.lesson.title}</> : <>, {reading.lessons.length} lessons of {reading.lessons[0]?.unit_label}</>}.
            Which class is it for?
          </p>
          <div className="flex flex-wrap gap-2">
            {(fits.length ? fits : classes || []).map((c) => (
              <button key={c.class_id} type="button" disabled={busy} onClick={() => save(c.class_id)}
                className="px-3 py-1.5 rounded-xl text-[13px] font-extrabold disabled:opacity-60"
                style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-dark)' }}>
                {c.name}
              </button>
            ))}
          </div>
        </div>
      )}
      {busy && <p className="text-[13px] inline-flex items-center gap-2" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin" /> Saving…</p>}
      {said && <p role="status" className="rounded-xl px-3 py-2 text-[13.5px]" style={{ background: '#E6F0EC', color: 'var(--text-dark)' }}>{said}</p>}
      {opened && <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{opened}</p>}
      {error && <p role="alert" className="text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}

      {(!data || !data.lessons.length) && <Setup />}

      {(classes || []).length > 1 && data && (
        <label className="block text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
          Class{' '}
          <select value={classId || ''} onChange={(e) => setClassId(e.target.value)} className="ml-1 rounded-lg px-2 py-1 text-[13px]"
            style={{ border: '1px solid var(--border)', background: 'white' }}>
            {(classes || []).map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
          </select>
        </label>
      )}
      {data && data.lessons.length > 0 && (
        <Saved data={data} onOpened={(sameTab, lesson) => setOpened(sameTab
          ? `Opened ${lesson.lesson_label} in your HMH tab. Click ${LULIA_BOOKMARK_NAME} there for its standards and I Can.`
          : `Opened ${lesson.lesson_label} in a new tab. If HMH asks you to sign in, open the lesson from your HMH tab instead, then click ${LULIA_BOOKMARK_NAME}.`)} />
      )}
      {data && !data.lessons.length && classId && (
        <p className="text-[13px]" style={{ color: 'var(--text-light)' }}>No HMH lessons saved for {className(classId) || 'this class'} yet.</p>
      )}
    </div>
  );
}

export default function AddFromHmhPage() {
  return <Suspense fallback={null}><AddFromHmh /></Suspense>;
}
