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
import { plainError } from '@/lib/plainError.mjs';
import BookmarkDragHint from '@/components/bookmarks/BookmarkDragHint';
import HmhMatches from '@/components/HmhMatches';
import { useClassContext } from '@/components/ClassContext';
import { useAuth } from '@/components/AuthContext';
import { standardsOf } from '@/lib/usStates';
import { misfit } from '@/lib/classFit.mjs';
import { receiptText } from '@/lib/hmhShelf.mjs';
import { NewestBookmarkLink, OldBookmark } from '@/components/bookmarks/LuliaBookmark';
import { lastReaderMethod, recordReaderLaunch } from '@/lib/readerLaunch.mjs';
import { LULIA_BOOKMARK_NAME, bookmarkHere, keepBookmark, luliaBookmarkHref } from '@/lib/luliaBookmark.mjs';
import {
  BOOK_MSG, DO, DONE, FINISHED, HELLO, HMH_ORIGIN, HMH_USE_LABELS, PING, PROGRAMS_KEY, READING, READY, STOPPED, chosenKey,
  classForProgram, classesForProgram, lessonPlace, noProgramNote, parseBookContents, programNameFor, readHmh, readTilesKey, tilesToRead,
  unitsToRead, wrongPage,
} from '@/lib/hmhContents.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function plain(error) {
  return plainError(error, "Lulia couldn't save that. Try again in a moment.");
}

function Setup({ extension, readerName }) {
  const { teacher } = useAuth();
  const link = useRef(null);
  const [ready, setReady] = useState(true);
  const [old, setOld] = useState(false);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    const here = bookmarkHere(window.localStorage);
    setReady(here.onBar && !here.old);
    setOld(here.old);
  }, []);
  useEffect(() => { link.current?.setAttribute('href', luliaBookmarkHref(window.location.origin)); }, [ready]);
  const keep = (value) => {
    setReady(value); setOld(false);
    keepBookmark(window.localStorage, value);
  };
  async function copy() {
    try { await navigator.clipboard.writeText(luliaBookmarkHref(window.location.origin)); setCopied(true); } catch { setCopied(false); }
  }
  return (
    <div className="rounded-2xl p-5 space-y-4" style={card}>
      {!ready && !extension && <BookmarkDragHint name={LULIA_BOOKMARK_NAME} place="your HMH lesson" />}
      <ol className="list-decimal ml-5 space-y-3 text-[14px]" style={{ color: 'var(--text-mid)' }}>
        {!ready && !extension && (
          <li>
            <b style={{ color: 'var(--text-dark)' }}>{old ? 'Once more:' : 'Once:'}</b>{' '}
            {old ? 'your 🟧 Lulia bookmark is an older one. Right-click it on your bar, choose Delete, then drag this one up.'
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
          Open the class here in Lulia, then open HMH Ed the way you usually do (through Clever). On any HMH page, even its
          home page, click <b>{readerName}</b>. Lulia opens that class&apos;s HMH program, right there in HMH, lists
          its lessons and reads the <b>I Can</b> and <b>{standardsOf(teacher?.state_code)}</b> of the lessons your calendar uses, or of the unit
          you choose. Leave the HMH tab open while it works; click its note to stop it.
        </li>
        <li>
          For <b>student book page numbers</b>, open your <b>Student eBook</b> in HMH and click <b>{readerName}</b> there,
          once per book. Lulia turns through the book&apos;s contents pages only.
        </li>
        <li>
          Lulia only opens Discover and lesson pages and only presses buttons that show things. It reads titles, numbers,
          links, the I Can line and standard codes, never HMH&apos;s lessons, student pages, classes or Reports.
        </li>
      </ol>
      {extension && <Link href="/settings#bookmark" className="text-[12px] font-bold underline">Bookmark setup</Link>}
      {ready && !extension && (
        <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
          The bookmark is on your bar on this computer. <NewestBookmarkLink />{' '}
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
  print: 'Week Plan suggests student book pages and HMH’s printable pieces, and makes no sheet for a part they cover.',
  online: 'Week Plan suggests HMH’s online lessons, and makes no sheet for a part they cover.',
  both: 'Week Plan suggests printed pages and HMH’s online lessons side by side, and makes no sheet for a part they cover.',
  lulia: 'Week Plan makes Lulia’s own sheet for HMH’s warm-up, worksheet, challenge, fluency, and exit-ticket pieces. Lulia works from the lesson’s title, I Can and standards, and writes every problem itself.',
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
    const key = `${lesson.program_name}|${lesson.group_name || ''}|${lesson.unit_label}|${lesson.unit_name}`;
    let group = groups.find((g) => g.key === key);
    if (!group) { group = { key, program: [lesson.program_name, lesson.group_name].filter(Boolean).join(' · '), unit: [lesson.unit_label, lesson.unit_name].filter(Boolean).join(': '), lessons: [] }; groups.push(group); }
    group.lessons.push(lesson);
  }
  return (
    <div className="space-y-3">
      <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
        {data.pacing.lessons
          ? <><b style={{ color: 'var(--text-dark)' }}>{data.pacing.matched} of your {data.pacing.lessons} calendar lessons</b> {data.pacing.matched === 1 ? 'carries its' : 'carry their'} HMH lesson.
            {' '}Week Plan uses their standards and I Can wherever your calendar has none of its own.</>
          : <>This class has no lesson calendar. <Link href="/curriculum?tab=hmh" className="font-bold underline underline-offset-2">Choose the lessons you will teach on Curriculum</Link>, and Week Plan works from them.</>}
        {data.pacing.lessons > 0 && !data.pacing.matched && (
          <> None matches by its number or HMH&apos;s own title. Match your calendar to HMH above.</>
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
  const { teacher } = useAuth();
  const { classes, activeClassId, setActiveClassId, loading: classesLoading } = useClassContext();
  const [reading, setReading] = useState(null);
  // The class tab at the top decides what this page shows (Phase 113). An HMH page for another class is saved to that
  // class and said so, with a button to open it; the teacher's tab never moves by itself.
  const classId = activeClassId || null;
  const [data, setData] = useState(null);
  const [matches, setMatches] = useState(null);         // the calendar's coming lessons and their HMH lessons (Phase 115)
  const [loadError, setLoadError] = useState('');       // the class's saved HMH lessons did not load; nothing is known about them
  const [matchesFailed, setMatchesFailed] = useState(false);
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [said, setSaid] = useState(null);              // { text, classId } once a page is saved
  const [opened, setOpened] = useState('');
  const [launch, setLaunch] = useState(null);
  const [handoffExpired, setHandoffExpired] = useState(false);
  const extension = launch?.via === 'extension';
  const readerName = extension ? 'the Lulia toolbar icon' : LULIA_BOOKMARK_NAME;

  // A link may name the class to open with; after that the tab decides.
  const askedClass = useRef(false);
  useEffect(() => {
    if (askedClass.current || classesLoading) return;
    askedClass.current = true;
    const asked = params.get('class');
    if (!asked) return;
    if (asked !== activeClassId && (classes || []).some((c) => c.class_id === asked)) setActiveClassId(asked);
    const url = new URL(window.location.href);            // a reload opens the class the teacher went to since
    url.searchParams.delete('class');
    window.history.replaceState(null, '', url);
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
    const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/hmh`, {
      method: 'PUT', body: JSON.stringify({ reading: clean, chosen: chosenFor(clean.program.id) === toClass }) });
    if (toClass === classIdRef.current) setData({ lessons: result.lessons, pacing: result.pacing, book: result.book, hmh_use: result.hmh_use });
    return result;
  }

  // The class open in Lulia decides what one click reads (Phase 114): its HMH program, what its calendar needs first, and,
  // when its calendar cannot say which HMH lessons it uses, the program's whole list, then the units the teacher picks.
  const waitingDrive = useRef(null);
  const pick = useRef(null);                            // answers "which unit?" while the drive waits for the teacher

  // `lessonPage` is the program and name of the lesson page HMH was on, when it was on one.
  function runDrive(lessonPage) {
    if (!classesReady.current) { waitingDrive.current = { lessonPage }; return; }
    if (!driving.current) drivePage(lessonPage);
  }

  function chosenFor(programId) {
    try { return window.localStorage.getItem(chosenKey(programId)); } catch { return null; }
  }

  async function drivePage(lessonPage) {
    driving.current = true; stopped.current = false;
    const lines = [];
    const cls = (classesRef.current || []).find((c) => c.class_id === classIdRef.current);
    const whose = { classId: cls?.class_id || null, className: cls?.name || '' };
    // What this run saved, for the receipt at its end (Phase 124): each lesson once, however often HMH showed it.
    const tally = { listed: new Set(), read: new Set(), standards: new Set(), skipped: 0 };
    const receipt = () => receiptText(whose.className, { listed: tally.listed.size, read: tally.read.size, standards: tally.standards.size, skipped: tally.skipped });
    const show = (extra) => setDrive({ ...whose, running: true, lines: [...lines], ...extra });
    const line = (said) => { lines.push(said); show(); };
    const finish = (summary, refused = false) => { pick.current = null; if (classIdRef.current) loadMatches(classIdRef.current); setDrive({ ...whose, running: false, lines: [...lines], summary, refused, receipt: receipt() }); tellHmh(summary); driving.current = false; };
    show();
    try {
      if (!cls) { finish('Open a class in Lulia, then click 🟧 Lulia in HMH again.'); return; }
      const onLesson = !!lessonPage && !misfit(lessonPage.name, cls, { chosen: chosenFor(lessonPage.id) === cls.class_id });
      const needs = (await apiFetch('/api/v1/textbook/needs')).classes || [];
      const need = needs.find((c) => c.class_id === cls.class_id);
      const others = needs.filter((c) => c.class_id !== cls.class_id && (c.modules.length || c.refs.length)).map((c) => c.name);
      const tellOthers = () => { if (others.length) line(`${others.join(' and ')} also need${others.length === 1 ? 's' : ''} HMH for the calendar. Open that class here, then click 🟧 Lulia again.`); };
      const now = await apiFetch(`/api/v1/textbook/classes/${cls.class_id}`);
      const kept = need?.program || (now.lessons[0] && { id: now.lessons[0].program_id, name: now.lessons[0].program_name }) || null;
      const readNow = () => { try { return now.lessons.length ? JSON.parse(window.localStorage.getItem(readTilesKey(cls.class_id, name)) || '[]') : []; } catch { return []; } };
      if (onLesson && !(need && (need.modules.length || need.refs.length))) { finish('That was one lesson’s page. For the rest of the program, click 🟧 Lulia on HMH’s home page or Discover.'); return; }

      const listed = await ask('programs', {}, 'Lulia is looking at your HMH programs…');
      if (listed.error) { finish('Lulia could not open HMH Discover. Wait for HMH to finish loading, then click 🟧 Lulia again.'); return; }
      const programs = listed.programs || [];
      setPrograms(programs);
      try { window.localStorage.setItem(PROGRAMS_KEY, JSON.stringify(programs)); } catch { /* private mode */ }
      const name = programNameFor(cls, programs, kept?.name, { chosen: !!kept && chosenFor(kept.id) === cls.class_id });
      if (!name) { finish(noProgramNote(cls, programs) || `Your HMH lists no program for ${cls.name}.`, true); return; }

      const opened = await ask('program', { name }, `Opening ${name} for ${cls.name}…`);
      if (opened.error) { finish(`Lulia could not find ${name} in your HMH.`); return; }
      let lists = 0;
      const read = readNow();
      const readTiles = async (labels) => {
        for (let i = 0; i < labels.length && !stopped.current; i += 1) {
          const label = labels[i];
          show({ label: `Reading the lessons of ${name} for ${cls.name}: ${label} (${i + 1} of ${labels.length}). Leave your HMH tab open.` });
          const got = await ask('tile', { label }, `Reading ${label} of ${name}…`);
          const clean = got.reading && readHmh(got.reading);
          if (!clean && (got.error === 'timeout' || got.error === 'gone')) return false;
          if (!clean) { line(`${name} lists no lessons for ${label}.`); continue; }
          const wrong = wrongPage(clean, { program: name });
          if (wrong) { tally.skipped += 1; line(`${wrong}. Nothing from that page was saved.`); continue; }
          await saveTo(cls.class_id, clean);
          clean.lessons.forEach((l) => tally.listed.add(l.ref));
          lists += clean.lessons.length;
          if (!read.includes(label)) read.push(label);
          try { window.localStorage.setItem(readTilesKey(cls.class_id, name), JSON.stringify(read)); } catch { /* private mode */ }
        }
        return true;
      };
      const needNow = async () => need && ((await apiFetch('/api/v1/textbook/needs')).classes || []).find((c) => c.class_id === cls.class_id);
      const lostHmh = 'HMH stopped answering. Lulia kept what it had read; click 🟧 Lulia in HMH again.';
      if (!await readTiles(tilesToRead(opened.tiles, need, { read, calendarOnly: onLesson }))) { finish(lostHmh); return; }
      // The calendar's modules are listed now: when its lessons still match none, the rest of the program is listed too.
      let fresh = await needNow();
      if (fresh && !onLesson && !await readTiles(tilesToRead(opened.tiles, { ...fresh, modules: [] }, { read }))) { finish(lostHmh); return; }
      if (lists) { line(`${cls.name}: ${lists} lessons listed from ${name}.`); fresh = await needNow(); }

      const readLessons = async (items, what) => {
        const titles = new Map((await apiFetch(`/api/v1/textbook/classes/${cls.class_id}`)).lessons.map((l) => [l.lesson_ref, l.title]));
        let done = 0;
        for (let i = 0; i < items.length && !stopped.current; i += 1) {
          show({ label: `Reading I Can and standards for ${what}: lesson ${i + 1} of ${items.length}. Leave your HMH tab open.` });
          const step = () => ask('lesson', { program: items[i].program, ref: items[i].ref }, `Reading lesson ${i + 1} of ${items.length} of ${what}…`);
          const asked = { program: name, ref: items[i].ref, title: titles.get(items[i].ref) || items[i].title };
          let got = await step();
          let clean = got.reading && readHmh(got.reading);
          // HMH can still be showing the lesson before: look once more, and never save one lesson's standards as another's.
          if (wrongPage(clean, asked)) { got = await step(); clean = got.reading && readHmh(got.reading); }
          const wrong = wrongPage(clean, asked);
          if (wrong) { tally.skipped += 1; line(`${wrong}. Nothing from that page was saved.`); continue; }
          if (clean) {
            const kept = (await saveTo(cls.class_id, clean)).lesson;
            tally.read.add(items[i].ref);
            if (kept && (kept.target_standards.length || kept.review_standards.length)) tally.standards.add(items[i].ref);
            done += 1;
          } else if (got.error === 'timeout' || got.error === 'gone') return { done, lost: true };
          else tally.skipped += 1;
        }
        return { done, lost: false };
      };
      const refs = (fresh?.refs || []).map((r) => ({ ref: r.ref, program: r.program_id }));
      if (refs.length && !stopped.current) {
        const { done, lost } = await readLessons(refs, `${cls.name}’s calendar`);
        line(`${done} calendar lesson${done === 1 ? '' : 's'} read for standards and I Can.`);
        if (lost) { finish(lostHmh); return; }
      }
      const gapIn = (n) => (n ? (n.unnamed || 0) + (n.unmatched || 0) : 0);
      let gap = gapIn(fresh);
      if (gap) line(`${gap} of the calendar’s ${fresh.window} lessons in the next four weeks name no HMH lesson by its number.`);

      // Lulia suggests an HMH lesson for each from its words; the teacher accepts or changes them below, and only then are
      // they read and put on their days.
      let suggested = 0;
      if (gap && !onLesson && !stopped.current) {
        show({ label: 'Looking through your book for the lessons your calendar names…' });
        const got = await apiFetch(`/api/v1/textbook/classes/${cls.class_id}/matches/suggest`, { method: 'POST' }).catch(() => null);
        if (got && cls.class_id === classIdRef.current) setMatches(got);
        if (got?.note) line(got.note);
        suggested = got?.waiting || 0;
        if (suggested) {
          await ask('program', { name }, 'Lulia suggested HMH lessons for your calendar. Check them in Lulia.', 30000);
          const used = await new Promise((resolve) => {
            pick.current = resolve;
            show({ label: `Check Lulia’s suggestions for ${suggested} of ${cls.name}’s lessons below and press Use these. Lulia then reads them in HMH.`, review: true });
          });
          pick.current = null;
          if (used) {
            fresh = await needNow();
            if (!await readTiles(tilesToRead(opened.tiles, fresh, { read, calendarOnly: true }))) { finish(lostHmh); return; }
            fresh = await needNow();
            const more = (fresh?.refs || []).map((r) => ({ ref: r.ref, program: r.program_id }));
            if (more.length && !stopped.current) {
              const { done, lost } = await readLessons(more, `${cls.name}’s calendar`);
              line(`${done} matched lesson${done === 1 ? '' : 's'} read for standards and I Can.`);
              if (lost) { finish(lostHmh); return; }
            }
            gap = gapIn(fresh);
          }
          if (cls.class_id === classIdRef.current) loadMatches(cls.class_id);
        }
      }

      // No calendar, or one that cannot say which lessons: the teacher says which units to read.
      while (!onLesson && ((gap && !suggested) || !fresh) && !stopped.current) {
        const units = unitsToRead((await apiFetch(`/api/v1/textbook/classes/${cls.class_id}`)).lessons.filter((l) => l.program_name === name));
        if (!units.length) break;
        await ask('program', { name }, 'Lulia has the lesson list. Choose your unit in Lulia.', 30000);
        const unit = await new Promise((resolve) => { pick.current = resolve; show({ label: `Which unit is ${cls.name} on? Lulia reads its lessons’ I Can and standards in HMH.`, units }); });
        pick.current = null;
        if (!unit || !unit.lessons) break;
        const { done, lost } = await readLessons(unit.lessons, unit.name);
        line(`${unit.name}: ${done} lesson${done === 1 ? '' : 's'} read for standards and I Can.`);
        if (lost) { finish(lostHmh); return; }
      }
      if (stopped.current) { finish('Stopped. Lulia kept everything it had read.'); return; }
      tellOthers();
      finish(lists || refs.length ? `Done. ${cls.name} has its HMH lessons from ${name}.` : `${cls.name} already has its HMH lessons from ${name}.`);
    } catch (e) {
      finish(`Lulia stopped. ${plain(e)}`, true);
    }
  }

  function stopDrive() { stopped.current = true; pick.current?.(null); }

  function loadMatches(id) {
    apiFetch(`/api/v1/textbook/classes/${id}/matches`)
      .then((m) => { if (id === classIdRef.current) { setMatches(m); setMatchesFailed(false); } })
      .catch(() => { if (id === classIdRef.current) setMatchesFailed(true); });
  }

  // Phase 108: the Student eBook's contents pages, read by the bookmark, give each lesson its student book pages. They go
  // to the class the book is for (the one class of its grade and subject, else the one it went to before).
  const [bookChoice, setBookChoice] = useState(null);     // { book, lessons, fits } when the class is not plain
  const bookKey = (id) => `lulia.hmh.book.chosen.${id}`;

  async function saveBook(toClass, book, lessons, chosen = false) {
    setBookChoice(null);
    try {
      const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/book`, {
        method: 'PUT', body: JSON.stringify({ book: { id: book.id, title: book.title, lessons }, chosen }) });
      if (chosen) { try { window.localStorage.setItem(bookKey(book.id), toClass); } catch { /* private mode */ } }
      const name = (classesRef.current || []).find((c) => c.class_id === toClass)?.name || 'your class';
      if (toClass === classIdRef.current) setData({ lessons: result.lessons, pacing: result.pacing, book: result.book, hmh_use: result.hmh_use });
      if (toClass === classIdRef.current) loadMatches(toClass);
      const summary = `Saved student book pages for ${result.saved} lessons of ${book.title} to ${name}.`
        + (result.pacing.with_pages ? ` ${result.pacing.with_pages} of your calendar lessons now show their pages.` : '');
      setDrive({ classId: toClass, className: name, running: false, lines: [], summary, news: true });
      tellHmh(summary);
    } catch (e) {
      setDrive({ classId: toClass, className: (classesRef.current || []).find((c) => c.class_id === toClass)?.name || '', running: false, lines: [], summary: plain(e), refused: true, news: true });
      tellHmh(plain(e));
    }
  }

  // A book can arrive before this page has the teacher's classes (Lulia was just opened by the eBook's tab): hold it.
  const waitingBook = useRef(null);
  const classesReady = useRef(false);
  classesReady.current = !classesLoading;
  useEffect(() => {
    if (classesLoading) return;
    if (waitingDrive.current) { const { lessonPage } = waitingDrive.current; waitingDrive.current = null; runDrive(lessonPage); }
    if (!waitingBook.current) return;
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
    let chosenId = null;
    try { chosenId = window.localStorage.getItem(bookKey(book.id)); } catch { /* private mode */ }
    const fits = classesForProgram(book.title, all);
    const target = classForProgram(book.title, all, { activeId: classIdRef.current, chosenId });
    if (target) { saveBook(target, book, lessons, !fits.some((c) => c.class_id === target)); return; }
    // The book's name fits two classes, or none: the teacher says, and only classes of its own subject are offered.
    const offer = fits.length ? fits : all.filter((c) => !misfit(book.title, c, { chosen: true }));
    if (!offer.length) {
      const summary = `Nothing was saved. That book is ${book.title}, and none of your classes is for it.`;
      setDrive({ running: false, lines: [], summary, refused: true }); tellHmh(summary); return;
    }
    setDrive(null);
    setBookChoice({ book, lessons, fits: offer, chosen: !fits.length });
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
    setLaunch({ via: lastReaderMethod(window.localStorage, 'hmh') });
    const timer = window.opener ? window.setTimeout(() => setHandoffExpired(true), 10000) : null;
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
      if (e.data.type === STOPPED) { stopDrive(); return; }
      if (e.data.type === BOOK_MSG) { hmhOrigin.current = e.origin; keepBook(e.data.book); return; }
      if (e.data.type !== READING && e.data.type !== HELLO) return;
      hmhOrigin.current = e.origin;
      window.clearTimeout(timer);
      setHandoffExpired(false);
      setLaunch(recordReaderLaunch(window.localStorage, 'hmh', e.data));
      if (e.data.reading) {
        const clean = readHmh(e.data.reading);
        if (clean) { setReading(clean); setError(''); setSaid(null); setRefused(null); } else if (e.data.type === READING) setError('Lulia could not read a lesson here. In HMH, open a lesson with its title and lesson number visible, then try again. For student book page numbers, open the Student eBook contents.');
      }
      if (e.data.type === HELLO && e.data.mode === 'book') {
        setDrive({ running: true, lines: [], label: 'Lulia is reading the contents pages of your student book. Leave that tab open.' });
        return;
      }
      if (e.data.type === HELLO) { const here = e.data.reading?.lesson && readHmh(e.data.reading); runDrive(here ? here.program : null); }
    }
    window.addEventListener('message', hear);
    if (hmhTab.current) hmhTab.current.postMessage({ type: READY }, '*');
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('message', hear);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!classId) return undefined;
    let current = true;
    setData(null); setOpened(''); setMatches(null); setError(''); setLoadError(''); setMatchesFailed(false);
    loadMatches(classId);
    apiFetch(`/api/v1/textbook/classes/${classId}`).then((d) => { if (current) setData(d); }).catch((e) => { if (current) setLoadError(plain(e)); });
    return () => { current = false; };
  }, [classId, reload]);

  // The class open in Lulia decides. An HMH page that does not belong in it is never saved, and Lulia says why, where it
  // belongs, and (for a level or another grade of the same subject) lets the teacher say it is for this class after all.
  const [refused, setRefused] = useState(null);          // { message, reading, goTo, canUse }
  const openCls = (classes || []).find((c) => c.class_id === classId);
  const chosenId = reading ? chosenFor(reading.program.id) : null;
  const wrong = reading && !classesLoading
    ? (openCls ? misfit(reading.program.name, openCls, { chosen: chosenId === classId })
      : classesForProgram(reading.program.name, classes).length ? null
        : { reason: 'none', message: `Nothing was saved. That is ${reading.program.name}, and none of your classes is for it.` })
    : null;
  const fits = reading ? classesForProgram(reading.program.name, classes) : [];
  const target = reading && !classesLoading && !wrong ? (openCls ? classId : classForProgram(reading.program.name, classes, { chosenId })) : null;
  useEffect(() => {
    if (!wrong) return;
    setRefused({ classId, message: wrong.message, reading, goTo: fits.length === 1 ? fits[0] : null,
      canUse: ['level', 'grade', 'other'].includes(wrong.reason) ? openCls : null });
    setReading(null);
  }, [wrong?.message]); // eslint-disable-line react-hooks/exhaustive-deps

  async function save(toClass, reading, chosen = false) {
    if (!reading || !toClass || busy) return;
    setBusy(true); setError(''); setRefused(null);
    try {
      const result = await apiFetch(`/api/v1/textbook/classes/${toClass}/hmh`, { method: 'PUT', body: JSON.stringify({ reading, chosen }) });
      if (chosen) { try { window.localStorage.setItem(chosenKey(reading.program.id), toClass); } catch { /* private mode */ } }
      const name = (classes || []).find((c) => c.class_id === toClass)?.name || 'your class';
      const elsewhere = toClass !== classIdRef.current;
      if (result.lesson) {
        const l = result.lesson;
        const codes = [...l.target_standards, ...l.review_standards];
        setSaid({ classId: toClass, openWas: classIdRef.current, text: `Saved ${[reading.lesson.unit_label, reading.lesson.label].filter(Boolean).join(', ')} to ${name}: `
          + (codes.length ? `${codes.length} standard${codes.length === 1 ? '' : 's'}` : (l.standards_shown ? 'none of its standards are ones Lulia knows for this class' : 'HMH showed no standards'))
          + (l.i_can ? ' and its I Can.' : '.')
          + (l.unknown_standards.length ? ` Left out: ${l.unknown_standards.join(', ')}.` : '') });
      } else {
        setSaid({ classId: toClass, openWas: classIdRef.current, text: `Saved ${result.saved} lessons of ${reading.lessons[0]?.unit_label || reading.program.name} to ${name}.` });
      }
      if (!elsewhere) setData({ lessons: result.lessons, pacing: result.pacing, book: result.book, hmh_use: result.hmh_use });
      setReading(null);
    } catch (e) {
      setError(plain(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { if (reading && target) save(target, reading, chosenId === target); }, [reading, target]); // eslint-disable-line react-hooks/exhaustive-deps

  const className = (id) => (classes || []).find((c) => c.class_id === id)?.name;
  const away = Boolean(drive?.classId && drive.classId !== classId);
  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <Link href="/curriculum?tab=hmh" className="inline-flex items-center gap-1 text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> Curriculum
      </Link>
      <div className="flex items-center gap-2.5">
        <BookOpen className="w-6 h-6" style={{ color: 'var(--coral)' }} />
        <h1 className="font-serif text-[28px]" style={{ color: 'var(--text-dark)' }}>Add from HMH</h1>
        {openCls && <span className="text-[14px] font-bold mt-1.5" style={{ color: 'var(--text-light)' }}>{openCls.name}</span>}
      </div>
      <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
        Your HMH lessons in Lulia: each lesson&apos;s HMH link, its I Can and the {standardsOf(teacher?.state_code)} HMH gives it, on the matching day
        of your calendar. Every sheet Lulia makes for that day then carries those standards.
      </p>

      {handoffExpired && <p role="status">Lulia is still waiting for HMH. Return to your HMH tab and click the same Lulia icon or bookmark again.</p>}
      {launch?.via === 'bookmark' && launch.old && <OldBookmark />}

      {/* A run is for one class: on another class's tab it is one line that leads back, and nothing once it is done. */}
      {drive && away && (drive.running || drive.news) && (
        <div className="rounded-2xl px-4 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-1" style={card} role="status" aria-label="Reading HMH for another class">
          <p className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
            {!drive.running ? drive.summary : drive.units || drive.review ? `${drive.className} is waiting for your answer.` : `Lulia is reading HMH for ${drive.className}. It carries on while you are here.`}
          </p>
          <button type="button" onClick={() => setActiveClassId(drive.classId)} className="text-[13px] font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
            Open {drive.className}
          </button>
        </div>
      )}
      {drive && !away && (
        <div className="rounded-2xl p-4 space-y-1.5" style={card} role="status" aria-live="polite" aria-label="Reading HMH">
          <p className="flex items-center gap-2 text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>
            {drive.running
              ? (drive.units || drive.review ? <BookOpen className="w-4 h-4 shrink-0" style={{ color: 'var(--coral)' }} />
                : <span className="inline-flex w-4 h-4 shrink-0 overflow-hidden"><Loader2 className="w-4 h-4 animate-spin" /></span>)
              : drive.refused ? <span aria-hidden="true" style={{ color: '#C2412D' }}>✕</span>
                : <Check className="w-4 h-4 shrink-0" style={{ color: 'var(--sage)' }} />}
            {drive.running ? (drive.label || 'Lulia is reading HMH for this class. Leave your HMH tab open.') : drive.summary}
          </p>
          {drive.units && (
            <div className="pl-6 flex flex-wrap gap-1.5" role="group" aria-label="Units to read">
              {drive.units.map((unit) => (
                <button key={unit.key} type="button" onClick={() => pick.current?.(unit)}
                  className="px-2.5 py-1 rounded-lg text-[12.5px] font-bold text-left"
                  style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
                  {unit.name} <span style={{ color: 'var(--text-light)' }}>({unit.lessons.length})</span>
                </button>
              ))}
            </div>
          )}
          {drive.lines.map((text, i) => <p key={i} className="text-[13px] pl-6" style={{ color: 'var(--text-mid)' }}>{text}</p>)}
          {!drive.running && drive.receipt && (
            <p className="ml-6 mt-1 rounded-xl px-3 py-2 text-[13.5px]" style={{ background: '#E6F0EC', color: 'var(--text-dark)' }}>
              {drive.receipt}{' '}
              <Link href="/curriculum?tab=hmh" className="font-extrabold underline underline-offset-2">See them on Curriculum</Link>
            </p>
          )}
          {drive.running && (
            <button type="button" onClick={() => (drive.units || drive.review ? pick.current?.(null) : stopDrive())}
              className="ml-6 mt-1 px-3 py-1 rounded-xl text-[12.5px] font-extrabold"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
              {drive.units ? 'Done' : drive.review ? 'Not now' : 'Stop'}
            </button>
          )}
        </div>
      )}

      {refused && refused.classId === classId && (
        <div role="alert" className="rounded-2xl p-4 space-y-2" style={{ background: '#FDECEA', border: '1px solid #C2412D' }}>
          <p className="text-[14px] font-bold" style={{ color: '#8A2416' }}>{refused.message}</p>
          <div className="flex flex-wrap gap-2">
            {refused.goTo && refused.goTo.class_id !== classId && (
              <button type="button" onClick={() => { setRefused(null); setActiveClassId(refused.goTo.class_id); }}
                className="px-3 py-1.5 rounded-xl text-[13px] font-extrabold" style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-dark)' }}>
                Open {refused.goTo.name}, then click 🟧 Lulia again
              </button>
            )}
            {refused.canUse && (
              <button type="button" disabled={busy} onClick={() => save(refused.canUse.class_id, refused.reading, true)}
                className="px-3 py-1.5 rounded-xl text-[13px] font-bold disabled:opacity-60" style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                It is for {refused.canUse.name}: save it there
              </button>
            )}
            <button type="button" onClick={() => setRefused(null)} className="px-3 py-1.5 rounded-xl text-[13px] font-bold underline" style={{ color: 'var(--text-mid)' }}>OK</button>
          </div>
        </div>
      )}
      {reading && !classesLoading && !wrong && !target && (
        <div className="rounded-2xl p-4 space-y-2" style={card}>
          <p className="text-[14px]" style={{ color: 'var(--text-dark)' }}>
            From HMH: <b>{reading.program.name}</b>
            {reading.lesson ? <>, {lessonPlace(reading.lesson)}: {reading.lesson.title}</> : <>, {reading.lessons.length} lessons of {reading.lessons[0]?.unit_label}</>}.
            Which class is it for?
          </p>
          <div className="flex flex-wrap gap-2">
            {fits.map((c) => (
              <button key={c.class_id} type="button" disabled={busy} onClick={() => save(c.class_id, reading)}
                className="px-3 py-1.5 rounded-xl text-[13px] font-extrabold disabled:opacity-60"
                style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-dark)' }}>
                {c.name}
              </button>
            ))}
          </div>
        </div>
      )}
      {busy && <p className="text-[13px] inline-flex items-center gap-2" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin" /> Saving…</p>}
      {said && (said.classId === classId || said.openWas === classId) && (
        <p role="status" className="rounded-xl px-3 py-2 text-[13.5px]" style={{ background: '#E6F0EC', color: 'var(--text-dark)' }}>
          {said.text}
          {said.classId && said.classId !== classId && className(said.classId) && (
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
              <button key={c.class_id} type="button" onClick={() => saveBook(c.class_id, bookChoice.book, bookChoice.lessons, bookChoice.chosen)}
                className="px-3 py-1.5 rounded-xl text-[13px] font-extrabold"
                style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-dark)' }}>{c.name}</button>
            ))}
          </div>
        </div>
      )}

      {classId && !data && !loadError && (
        <p role="status" className="text-[13.5px] inline-flex items-center gap-2" style={{ color: 'var(--text-mid)' }}>
          <Loader2 className="w-4 h-4 animate-spin" /> Loading this class&apos;s HMH lessons…
        </p>
      )}
      {classId && !data && loadError && (
        <div role="alert" className="rounded-2xl p-4 space-y-2" style={{ background: '#FDECEA', border: '1px solid #C2412D' }}>
          <p className="text-[14px] font-bold" style={{ color: '#8A2416' }}>Lulia couldn&apos;t load this class&apos;s HMH lessons. Everything you saved is still there.</p>
          <button type="button" onClick={() => setReload((n) => n + 1)} className="px-3 py-1.5 rounded-xl text-[13px] font-extrabold"
            style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>Try again</button>
        </div>
      )}

      {data && !data.lessons.length && classId && (
        <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
          No HMH lessons saved for {className(classId) || 'this class'} yet.{' '}
          {noProgramNote(openCls, programs) || 'Lulia saves an HMH page to the class its program is for, so open this class’s program in HMH and click 🟧 Lulia there.'}
        </p>
      )}

      {(classId ? data && !data.lessons.length : !classesLoading) && <Setup extension={extension} readerName={readerName} />}

      {data && matchesFailed && !matches && (data.lessons.length > 0 || data.book) && (
        <p role="alert" className="text-[13px]" style={{ color: '#8A2416' }}>
          Lulia couldn&apos;t load your calendar&apos;s HMH matches. They are still saved.{' '}
          <button type="button" onClick={() => loadMatches(classId)} className="font-extrabold underline">Try again</button>
        </p>
      )}
      {data && classId && openCls && (
        <HmhMatches key={classId} classId={classId} className={openCls.name} matches={matches} onMatches={setMatches}
          onUsed={() => { apiFetch(`/api/v1/textbook/classes/${classId}`).then((d) => { if (classId === classIdRef.current) setData(d); }).catch(() => {}); pick.current?.(true); }} />
      )}

      {data && classId && (data.lessons.length > 0 || data.book) && <UseChoice value={data.hmh_use || 'print'} onChange={changeUse} />}

      {data && data.lessons.length > 0 && (
        <Saved data={data} onOpened={(sameTab, lesson) => setOpened(sameTab
          ? `Opened ${lesson.lesson_label} in your HMH tab. Click ${readerName} there for its standards and I Can.`
          : `Opened ${lesson.lesson_label} in a new tab. If HMH asks you to sign in, open the lesson from your HMH tab instead, then click ${readerName}.`)} />
      )}
    </div>
  );
}

export default function AddFromHmhPage() {
  return <Suspense fallback={null}><AddFromHmh /></Suspense>;
}
