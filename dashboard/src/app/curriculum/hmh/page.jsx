'use client';
// Add from HMH (Phase 106). The one 🟧 Lulia bookmark, clicked on an HMH Ed program's Discover page, hands this page
// the module's lessons (number, title, HMH link); clicked on a lesson's page, that lesson's I Can line and the Ohio
// standards HMH aligns it to. This page keeps them for the class the program is for, and Lulia gives each lesson in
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
  BOOK_MSG, DO, DONE, FINISHED, HELLO, HMH_ORIGIN, HMH_USE_LABELS, PING, PROGRAMS_KEY, READING, READY, STOPPED, classForProgram,
  classMemoryKey, classesForProgram, lessonPlace, noProgramNote, parseBookContents, programForClass, readHmh, tileLabels, unmatchedLines,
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
          Open HMH Ed the way you usually do (through Clever). On any HMH page, even its home page, click{' '}
          <b>{LULIA_BOOKMARK_NAME}</b>. Lulia opens the modules and lessons your calendars use in
          the next four weeks, right there in HMH, and reads each lesson&apos;s <b>I Can</b> and <b>Ohio standards</b>. Leave the
          HMH tab open while it works; click its note to stop it.
        </li>
        <li>
          For <b>student book page numbers</b>, open your <b>Student eBook</b> in HMH and click <b>{LULIA_BOOKMARK_NAME}</b> there,
          once per book. Lulia turns through the book&apos;s contents pages only.
        </li>
        <li>
          Lulia only opens Discover and lesson pages and only presses buttons that show things. It reads titles, numbers,
          links, the I Can line and standard codes, never HMH&apos;s lessons, student pages, classes or Reports.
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

/** The programs HMH listed the last time Lulia looked on this computer. */
function knownPrograms() {
  try { const names = JSON.parse(window.localStorage.getItem(PROGRAMS_KEY) || '[]'); return Array.isArray(names) ? names.filter((n) => typeof n === 'string') : []; } catch { return []; }
}

const USE_NOTE = {
  print: 'Next Week suggests student book pages and HMH’s printable pieces, and makes no sheet for a part they cover.',
  online: 'Next Week suggests HMH’s online lessons, and makes no sheet for a part they cover.',
  both: 'Next Week suggests printed pages and HMH’s online lessons side by side, and makes no sheet for a part they cover.',
};

/** How this class uses HMH (Phase 108): what Lulia suggests each day. Kept on the class, like its class length. */
function UseChoice({ value, onChange, busy }) {
  return (
    <div className="rounded-2xl p-4" style={card}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[13.5px] font-extrabold" style={{ color: 'var(--text-dark)' }}>How does this class use HMH?</span>
        <div role="radiogroup" aria-label="How this class uses HMH" className="flex gap-1">
          {Object.entries(HMH_USE_LABELS).map(([key, label]) => (
            <button key={key} type="button" role="radio" aria-checked={value === key} disabled={busy} onClick={() => onChange(key)}
              className="px-3 py-1 rounded-lg text-[12.5px] font-bold disabled:opacity-60"
              style={value === key ? { background: 'var(--coral)', color: 'white', border: '1px solid var(--coral)' }
                : { background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="text-[12px] mt-1.5" style={{ color: 'var(--text-light)' }}>{USE_NOTE[value] || USE_NOTE.print}</p>
    </div>
  );
}

function Pieces({ lesson }) {
  if (!lesson.book_pages && !(lesson.pieces || []).length) return null;
  return (
    <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
      {lesson.book_pages && <b style={{ color: 'var(--text-dark)' }}>Student book pp. {lesson.book_pages}</b>}
      {(lesson.pieces || []).map((piece, i) => (
        <span key={`${piece.title}-${i}`}>{lesson.book_pages || i ? ' · ' : ''}{piece.title}
          <span style={{ color: 'var(--text-light)' }}> ({piece.component}{piece.kind === 'online' ? ', online' : ''})</span></span>
      ))}
    </p>
  );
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
        {data.pacing.lessons > 0 && !data.pacing.matched && (
          <> None matches yet: Lulia goes by the module and lesson number (Module 6, Lesson 2) or HMH&apos;s own title.</>
        )}
        {data.book && <> Student book: <b style={{ color: 'var(--text-dark)' }}>{data.book.title}</b>, page numbers for {data.book.lessons} lessons.</>}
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
                <Pieces lesson={lesson} />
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
  const { classes, activeClassId, setActiveClassId, loading: classesLoading } = useClassContext();
  const [reading, setReading] = useState(null);
  // The class tab at the top decides what this page shows (Phase 113). An HMH page for another class is saved to that
  // class and said so, with a button to open it; the teacher's tab never moves by itself.
  const classId = activeClassId || null;
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [said, setSaid] = useState(null);              // { text, classId } once a page is saved
  const [opened, setOpened] = useState('');

  // A link may name the class to open with; after that the tab decides.
  const askedClass = useRef(false);
  useEffect(() => {
    if (askedClass.current || classesLoading) return;
    askedClass.current = true;
    const asked = params.get('class');
    if (asked && asked !== activeClassId && (classes || []).some((c) => c.class_id === asked)) setActiveClassId(asked);
  }, [params, classes, classesLoading, activeClassId, setActiveClassId]);

  const [programs, setPrograms] = useState([]);
  useEffect(() => { setPrograms(knownPrograms()); }, []);

  // Phase 107: the bookmark does the clicking in HMH. Lulia asks it for one step at a time (open a program, a module, a
  // lesson) and keeps what each step reads; what to read is what each class's calendar needs in the next four weeks.
  const [drive, setDrive] = useState(null);          // { running, lines, summary }
  const hmhOrigin = useRef(null);
  const hmhTab = useRef(null);                         // the HMH tab Lulia works with: its opener, or the tab that pinged
  const pending = useRef(new Map());
  const askSeq = useRef(0);
  const driving = useRef(false);
  const stopped = useRef(false);
  const classesRef = useRef(classes);
  classesRef.current = classes;
  const classIdRef = useRef(classId);
  classIdRef.current = classId;

  function ask(cmd, args, say, ms = 90000) {
    return new Promise((resolve) => {
      const id = ++askSeq.current;
      const timer = setTimeout(() => { pending.current.delete(id); resolve({ error: 'timeout' }); }, ms);
      pending.current.set(id, (result) => { clearTimeout(timer); resolve(result || { error: 'empty' }); });
      try {
        hmhTab.current.postMessage({ type: DO, id, cmd, args, say }, hmhOrigin.current);
      } catch {
        clearTimeout(timer); pending.current.delete(id); resolve({ error: 'gone' });
      }
    });
  }

  function tellHmh(say) {
    try { hmhTab.current?.postMessage({ type: FINISHED, say }, hmhOrigin.current); } catch { /* the HMH tab went away */ }
  }

  async function saveTo(toClass, clean) {
    const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/hmh`, { method: 'PUT', body: JSON.stringify({ reading: clean }) });
    try { window.localStorage.setItem(classMemoryKey(clean.program.id), toClass); } catch { /* private mode */ }
    if (toClass === classIdRef.current) setData({ lessons: result.lessons, pacing: result.pacing, book: result.book, hmh_use: result.hmh_use });
    return result;
  }

  async function runDrive() {
    if (driving.current) return;
    driving.current = true; stopped.current = false;
    const lines = [];
    const line = (text) => { lines.push(text); setDrive({ running: true, lines: [...lines] }); };
    const finish = (summary) => { setDrive({ running: false, lines: [...lines], summary }); tellHmh(summary); driving.current = false; };
    setDrive({ running: true, lines: [] });
    try {
      const needs = await apiFetch('/api/v1/textbook/needs');
      const work = (needs.classes || []).filter((c) => c.modules.length || c.refs.length);
      if (!work.length) {
        const gaps = unmatchedLines(needs.classes, knownPrograms());
        gaps.forEach(line);
        finish(!(needs.classes || []).length
          ? 'None of your classes has a lesson calendar yet, so there is nothing to look up. Add your calendar on Curriculum.'
          : gaps.length ? 'Lulia has nothing left to open in HMH for your calendars.'
            : 'Your calendars already have their HMH lessons and standards for the next four weeks.');
        return;
      }
      const listed = await ask('programs', {}, 'Lulia is looking at your HMH programs…');
      if (listed.error) { finish('Lulia could not open HMH Discover. Wait for HMH to finish loading, then click 🟧 Lulia again.'); return; }
      const programs = listed.programs || [];
      setPrograms(programs);
      try { window.localStorage.setItem(PROGRAMS_KEY, JSON.stringify(programs)); } catch { /* private mode */ }
      for (const cls of work) {
        if (stopped.current) break;
        const name = cls.program?.name && programs.includes(cls.program.name) ? cls.program.name : programForClass(cls, programs) || cls.program?.name;
        if (!name) { line(`${cls.name}: none of your HMH programs is for grade ${cls.grade_level} ${cls.subject}.`); continue; }
        let lists = 0;
        let standards = 0;
        if (cls.modules.length) {
          const opened = await ask('program', { name }, `Opening ${name} for ${cls.name}…`);
          if (opened.error) { line(`${cls.name}: Lulia could not find ${name} in your HMH.`); continue; }
          for (const label of tileLabels(opened.tiles, cls.modules)) {
            if (stopped.current) break;
            const got = await ask('tile', { label }, `Reading ${label} of ${name}…`);
            const clean = got.reading && readHmh(got.reading);
            if (clean) { await saveTo(cls.class_id, clean); lists += clean.lessons.length; } else line(`${cls.name}: ${name} shows no ${label}.`);
          }
        }
        const fresh = ((await apiFetch('/api/v1/textbook/needs')).classes || []).find((c) => c.class_id === cls.class_id);
        const refs = fresh?.refs || [];
        for (let i = 0; i < refs.length && !stopped.current; i += 1) {
          const got = await ask('lesson', { program: refs[i].program_id, ref: refs[i].ref },
            `Reading lesson ${i + 1} of ${refs.length} for ${cls.name}…`, 45000);
          const clean = got.reading && readHmh(got.reading);
          if (clean) { await saveTo(cls.class_id, clean); standards += 1; }
        }
        const left = (fresh?.unnamed || 0) + (fresh?.unmatched || 0);
        line(`${cls.name}: ${lists ? `${lists} lessons listed from ${name}, ` : ''}${standards} lesson${standards === 1 ? '' : 's'} with standards and I Can.`
          + (left ? ` ${left} calendar lesson${left === 1 ? '' : 's'} could not be matched to an HMH lesson.` : ''));
      }
      unmatchedLines((needs.classes || []).filter((c) => !work.includes(c)), programs).forEach(line);
      finish(stopped.current ? 'Stopped. Lulia kept everything it had read.' : 'Done. Lulia has read everything it could match to your calendars for the next four weeks.');
    } catch (e) {
      finish(`Lulia stopped: ${plain(e)}`);
    }
  }

  // Phase 108: the Student eBook's contents pages, read by the bookmark, give each lesson its student book pages. They go
  // to the class the book is for (the one class of its grade and subject, else the one it went to before).
  const [bookChoice, setBookChoice] = useState(null);     // { book, lessons, fits } when the class is not plain
  const bookKey = (id) => `lulia.hmh.book.${id}`;

  async function saveBook(toClass, book, lessons) {
    setBookChoice(null);
    try {
      const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/book`, {
        method: 'PUT', body: JSON.stringify({ book: { id: book.id, title: book.title, lessons } }) });
      try { window.localStorage.setItem(bookKey(book.id), toClass); } catch { /* private mode */ }
      const name = (classesRef.current || []).find((c) => c.class_id === toClass)?.name || 'your class';
      if (toClass === classIdRef.current) setData({ lessons: result.lessons, pacing: result.pacing, book: result.book, hmh_use: result.hmh_use });
      const summary = `Saved student book pages for ${result.saved} lessons of ${book.title} to ${name}.`
        + (result.pacing.with_pages ? ` ${result.pacing.with_pages} of your calendar lessons now show their pages.` : '');
      setDrive({ running: false, lines: [], summary });
      tellHmh(summary);
    } catch (e) {
      setDrive({ running: false, lines: [], summary: `Lulia could not keep that book: ${plain(e)}` });
    }
  }

  // A book can arrive before this page has the teacher's classes (Lulia was just opened by the eBook's tab): hold it.
  const waitingBook = useRef(null);
  const classesReady = useRef(false);
  classesReady.current = !classesLoading;
  useEffect(() => {
    if (classesLoading || !waitingBook.current) return;
    const raw = waitingBook.current;
    waitingBook.current = null;
    keepBook(raw);
  }, [classesLoading]); // eslint-disable-line react-hooks/exhaustive-deps

  function keepBook(raw) {
    if (!classesReady.current) { waitingBook.current = raw; return; }
    const book = raw && typeof raw === 'object' ? { id: String(raw.id || ''), title: String(raw.title || '').slice(0, 160) } : null;
    const lessons = parseBookContents(raw?.pages);
    if (!book?.id || !lessons.length) {
      const summary = 'Lulia found no lessons with page numbers in that book’s contents.';
      setDrive({ running: false, lines: [], summary }); tellHmh(summary); return;
    }
    const all = classesRef.current || [];
    let remembered = null;
    try { remembered = window.localStorage.getItem(bookKey(book.id)); } catch { /* private mode */ }
    const fits = classesForProgram(book.title, all);
    const target = classForProgram(book.title, all, { activeId: classIdRef.current, rememberedId: remembered });
    if (target) { saveBook(target, book, lessons); return; }
    setDrive(null);
    setBookChoice({ book, lessons, fits: fits.length ? fits : all });
  }

  async function changeUse(use) {
    if (!classId) return;
    try {
      await apiFetch('/api/v1/next-week/class-settings', { method: 'PUT', body: JSON.stringify({ class_id: classId, hmh_use: use }) });
      setData(await apiFetch(`/api/v1/textbook/classes/${classId}`));
    } catch (e) {
      setError(plain(e));
    }
  }

  // The bookmark opened this window: say ready to HMH's page. A bookmark from before Phase 107 then hands over one
  // reading; a newer one says hello (with the page it was on, if Lulia can read it) and waits for Lulia's steps.
  useEffect(() => {
    try { window.name = 'lulia-hmh'; } catch { /* ignore */ }
    hmhTab.current = window.opener || null;
    function hear(e) {
      if (!HMH_ORIGIN.test(e.origin) || !e.source || !e.data) return;
      if (e.data.type === PING) {
        // A bookmark clicked in another HMH tab found this window already open: work with that tab from now on.
        if (e.source !== hmhTab.current && driving.current) return;
        hmhTab.current = e.source;
        e.source.postMessage({ type: READY }, e.origin);
        return;
      }
      if (e.source !== hmhTab.current) return;
      if (e.data.type === DONE) { const done = pending.current.get(e.data.id); pending.current.delete(e.data.id); done?.(e.data.result); return; }
      if (e.data.type === STOPPED) { stopped.current = true; return; }
      if (e.data.type === BOOK_MSG) { hmhOrigin.current = e.origin; keepBook(e.data.book); return; }
      if (e.data.type !== READING && e.data.type !== HELLO) return;
      hmhOrigin.current = e.origin;
      if (e.data.reading) {
        const clean = readHmh(e.data.reading);
        if (clean) { setReading(clean); setError(''); setSaid(null); } else if (e.data.type === READING) setError('What came from HMH was not a page Lulia can read.');
      }
      if (e.data.type === HELLO && e.data.mode === 'book') {
        setDrive({ running: true, lines: [], label: 'Lulia is reading the contents pages of your student book. Leave that tab open.' });
        return;
      }
      if (e.data.type === HELLO) runDrive();
    }
    window.addEventListener('message', hear);
    if (hmhTab.current) hmhTab.current.postMessage({ type: READY }, '*');
    return () => window.removeEventListener('message', hear);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!classId) return undefined;
    let current = true;
    setData(null); setOpened('');
    apiFetch(`/api/v1/textbook/classes/${classId}`).then((d) => { if (current) setData(d); }).catch((e) => { if (current) setError(plain(e)); });
    return () => { current = false; };
  }, [classId]);

  const fits = reading ? classesForProgram(reading.program.name, classes) : [];
  const remembered = (() => {
    if (!reading) return null;
    try { return window.localStorage.getItem(classMemoryKey(reading.program.id)); } catch { return null; }
  })();
  const target = reading && !classesLoading ? classForProgram(reading.program.name, classes, { activeId: classId, rememberedId: remembered }) : null;

  async function save(toClass) {
    if (!reading || !toClass || busy) return;
    setBusy(true); setError('');
    try {
      const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/hmh`, { method: 'PUT', body: JSON.stringify({ reading }) });
      try { window.localStorage.setItem(classMemoryKey(reading.program.id), toClass); } catch { /* private mode */ }
      const name = (classes || []).find((c) => c.class_id === toClass)?.name || 'your class';
      const elsewhere = toClass !== classIdRef.current;
      const why = elsewhere ? `That HMH page is ${reading.program.name}. ` : '';
      if (result.lesson) {
        const l = result.lesson;
        const codes = [...l.target_standards, ...l.review_standards];
        setSaid({ classId: toClass, text: `${why}Saved ${[reading.lesson.unit_label, reading.lesson.label].filter(Boolean).join(', ')} to ${name}: `
          + (codes.length ? `${codes.length} standard${codes.length === 1 ? '' : 's'}` : (l.standards_shown ? 'none of its standards are ones Lulia knows for this class' : 'HMH showed no standards'))
          + (l.i_can ? ' and its I Can.' : '.')
          + (l.unknown_standards.length ? ` Left out: ${l.unknown_standards.join(', ')}.` : '') });
      } else {
        setSaid({ classId: toClass, text: `${why}Saved ${result.saved} lessons of ${reading.lessons[0]?.unit_label || reading.program.name} to ${name}.` });
      }
      if (!elsewhere) setData({ lessons: result.lessons, pacing: result.pacing, book: result.book, hmh_use: result.hmh_use });
      setReading(null);
    } catch (e) {
      setError(plain(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { if (reading && target) save(target); }, [reading, target]); // eslint-disable-line react-hooks/exhaustive-deps

  const className = (id) => (classes || []).find((c) => c.class_id === id)?.name;
  const openClass = (classes || []).find((c) => c.class_id === classId);
  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <Link href="/curriculum" className="inline-flex items-center gap-1 text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> Curriculum
      </Link>
      <div className="flex items-center gap-2.5">
        <BookOpen className="w-6 h-6" style={{ color: 'var(--coral)' }} />
        <h1 className="font-serif text-[28px]" style={{ color: 'var(--text-dark)' }}>Add from HMH</h1>
        {openClass && <span className="text-[14px] font-bold mt-1.5" style={{ color: 'var(--text-light)' }}>{openClass.name}</span>}
      </div>
      <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
        Your HMH lessons in Lulia: each lesson&apos;s HMH link, its I Can and the Ohio standards HMH gives it, on the matching day
        of your calendar. Every sheet Lulia makes for that day then carries those standards.
      </p>

      {drive && (
        <div className="rounded-2xl p-4 space-y-1.5" style={card} role="status" aria-live="polite" aria-label="Reading HMH">
          <p className="flex items-center gap-2 text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>
            {drive.running
              ? <span className="inline-flex w-4 h-4 shrink-0 overflow-hidden"><Loader2 className="w-4 h-4 animate-spin" /></span>
              : <Check className="w-4 h-4 shrink-0" style={{ color: 'var(--sage)' }} />}
            {drive.running ? (drive.label || 'Lulia is reading HMH for your calendars. Leave your HMH tab open; this takes a few seconds a lesson.') : drive.summary}
          </p>
          {drive.lines.map((text, i) => <p key={i} className="text-[13px] pl-6" style={{ color: 'var(--text-mid)' }}>{text}</p>)}
          {drive.running && (
            <button type="button" onClick={() => { stopped.current = true; }}
              className="ml-6 mt-1 px-3 py-1 rounded-xl text-[12.5px] font-extrabold"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
              Stop
            </button>
          )}
        </div>
      )}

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
      {said && (
        <p role="status" className="rounded-xl px-3 py-2 text-[13.5px]" style={{ background: '#E6F0EC', color: 'var(--text-dark)' }}>
          {said.text}
          {said.classId !== classId && className(said.classId) && (
            <>{' '}<button type="button" onClick={() => setActiveClassId(said.classId)} className="font-extrabold underline">Show {className(said.classId)}</button></>
          )}
        </p>
      )}
      {opened && <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{opened}</p>}
      {error && <p role="alert" className="text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}

      {bookChoice && (
        <div className="rounded-2xl p-4 space-y-2" style={card}>
          <p className="text-[14px]" style={{ color: 'var(--text-dark)' }}>
            Student book pages from <b>{bookChoice.book.title}</b> for {bookChoice.lessons.length} lessons. Which class is it for?
          </p>
          <div className="flex flex-wrap gap-2">
            {bookChoice.fits.map((c) => (
              <button key={c.class_id} type="button" onClick={() => saveBook(c.class_id, bookChoice.book, bookChoice.lessons)}
                className="px-3 py-1.5 rounded-xl text-[13px] font-extrabold"
                style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-dark)' }}>{c.name}</button>
            ))}
          </div>
        </div>
      )}

      {data && !data.lessons.length && classId && (
        <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
          No HMH lessons saved for {className(classId) || 'this class'} yet.{' '}
          {noProgramNote(openClass, programs) || 'Lulia saves an HMH page to the class its program is for, so open this class’s program in HMH and click 🟧 Lulia there.'}
        </p>
      )}

      {(!data || !data.lessons.length) && <Setup />}

      {data && classId && (data.lessons.length > 0 || data.book) && <UseChoice value={data.hmh_use || 'print'} onChange={changeUse} />}

      {data && data.lessons.length > 0 && (
        <Saved data={data} onOpened={(sameTab, lesson) => setOpened(sameTab
          ? `Opened ${lesson.lesson_label} in your HMH tab. Click ${LULIA_BOOKMARK_NAME} there for its standards and I Can.`
          : `Opened ${lesson.lesson_label} in a new tab. If HMH asks you to sign in, open the lesson from your HMH tab instead, then click ${LULIA_BOOKMARK_NAME}.`)} />
      )}
    </div>
  );
}

export default function AddFromHmhPage() {
  return <Suspense fallback={null}><AddFromHmh /></Suspense>;
}
