'use client';
// Add from IXL (Phase 104). The 🟧 Lulia IXL bookmark, clicked on IXL's Score Grid, opens this page and hands it what
// the grid holds: every student's SmartScore, questions answered and time on every skill. Names are matched to the
// class list here, in the teacher's browser; the server gets Lulia's own student IDs and the class's way of grading
// IXL, and fills one gradebook column a skill. The Score Grid's exported file works too, with SmartScores only.
import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowLeft, Check, ExternalLink, FileUp, Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import SupportFromReport from '@/components/gradebook/ScoreSupportReview';
import BookmarkDragHint from '@/components/bookmarks/BookmarkDragHint';
import { NewestBookmarkLink, OldBookmark } from '@/components/bookmarks/LuliaBookmark';
import { lastReaderMethod, recordReaderLaunch } from '@/lib/readerLaunch.mjs';
import { bookmarkHere, keepBookmark, luliaBookmarkHref } from '@/lib/luliaBookmark.mjs';
import { useClassContext } from '@/components/ClassContext';
import { useAuth } from '@/components/AuthContext';
import { standardsOf } from '@/lib/usStates';
import { skillsMisfit } from '@/lib/classFit.mjs';
import {
  GRID, IXL_BOOKMARK_NAME, IXL_ICON, IXL_ORIGIN, READY, SCORE_GRID_URL, classesFor, gridFromCsv, readGrid, subjectKind,
  IXL_SUBJECT, LULIA_SUBJECT, classNameFor, gridGrade, keptTicks, schoolYear, scoreGridUrl, subjectButtons as pickSubjects, ixlPayload, matchStudents, minutes,
  skillChoices, startingTicks, studentsFor, nearMatches, ixlChoicesFor, nameKey, readingCell, resultLine,
} from '@/lib/ixlGrid.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };
const field = 'rounded-lg px-2 py-1.5 text-[13px] font-bold w-[84px]';
const KINDS = [['classwork', 'Classwork'], ['homework', 'Homework'], ['quiz', 'Quiz'], ['test', 'Test']];
const matchKey = (classId) => `lulia.ixl.match.${classId}`;
// Pairs the teacher said are two different children, so Lulia does not ask about them again.
const notSameKey = (classId) => `lulia.ixl.notsame.${classId}`;

function IxlMark({ size = 18 }) {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={IXL_ICON} alt="IXL" width={size} height={size} className="inline-block align-middle" />;
}

function day(iso) {
  if (!iso) return '';
  const d = new Date(iso + 'T00:00:00');
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function Setup({ onFile, extension }) {
  const link = useRef(null);
  const [ready, setReady] = useState(false);
  const [copied, setCopied] = useState(false);
  useEffect(() => { setReady(bookmarkHere(window.localStorage).onBar); }, []);
  useEffect(() => { link.current?.setAttribute('href', luliaBookmarkHref(window.location.origin)); }, [ready]);
  const keep = (value) => { setReady(value); keepBookmark(window.localStorage, value); };
  async function copy() {
    try { await navigator.clipboard.writeText(luliaBookmarkHref(window.location.origin)); setCopied(true); } catch { setCopied(false); }
  }
  return (
    <div className="rounded-2xl p-5 space-y-4" style={card}>
      {!ready && !extension && <BookmarkDragHint name={IXL_BOOKMARK_NAME} place="your IXL Score Grid" />}
      <ol className="list-decimal ml-5 space-y-3 text-[14px]" style={{ color: 'var(--text-mid)' }}>
        {!ready && !extension && (
          <li>
            <b style={{ color: 'var(--text-dark)' }}>Once:</b> show your bookmarks bar (Ctrl+Shift+B), then drag this button up onto it.{' '}
            <a ref={link} onClick={(e) => e.preventDefault()} draggable
              className="inline-block px-2.5 py-1 rounded-lg text-[13px] font-extrabold cursor-grab align-middle"
              style={{ background: 'var(--coral)', color: 'white' }}>{IXL_BOOKMARK_NAME}</a>
            <span className="block text-[12px] mt-1" style={{ color: 'var(--text-light)' }}>
              Already have 🟧 Lulia Fill or 🟧 Lulia IXL? Right-click it on your bar and choose Delete: this one does both.
              No bookmarks bar? Press Ctrl+Shift+B. Dragging does not work?{' '}
              <button type="button" onClick={copy} className="font-bold underline">Copy the bookmark</button>
              {copied ? <>, then press Ctrl+Shift+O, choose ⋮ › Add new bookmark, name it {IXL_BOOKMARK_NAME} and paste it as the URL.</> : '.'}
            </span>
            <button type="button" onClick={() => keep(true)}
              className="mt-2.5 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-[13px] font-extrabold"
              style={{ background: 'white', border: '2px solid var(--sage)', color: 'var(--text-dark)' }}>
              <Check className="w-4 h-4" style={{ color: 'var(--sage)' }} /> Done, it&apos;s on my bar
            </button>
          </li>
        )}
        <li>
          Sign in to IXL, then{' '}
          <a href={SCORE_GRID_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-extrabold"
            style={{ color: 'var(--coral)' }}>
            <IxlMark size={16} /> open your Score Grid <ExternalLink className="w-3.5 h-3.5" />
          </a>
          . Set <b>Date range</b> to the dates of the IXL you are grading.
        </li>
        <li>
          Click <b>{extension ? 'the Lulia toolbar icon' : IXL_BOOKMARK_NAME}</b> on the Score Grid. Lulia opens with every student&apos;s SmartScore, questions
          answered and time, ready to add.
        </li>
      </ol>
      {ready && !extension && (
        <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
          The bookmark is on your bar on this computer. <NewestBookmarkLink />{' '}
          <button type="button" onClick={() => keep(false)} className="font-bold underline">Set it up again</button>
        </p>
      )}
      <div className="pt-3 text-[12.5px]" style={{ borderTop: '1px solid var(--border)', color: 'var(--text-mid)' }}>
        <label className="inline-flex items-center gap-1.5 font-extrabold cursor-pointer" style={{ color: 'var(--coral)' }}>
          <FileUp className="w-4 h-4" /> Or use the Score Grid&apos;s exported file
          <input type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} />
        </label>
        <span className="block mt-1" style={{ color: 'var(--text-light)' }}>
          The file has SmartScores only, so a questions goal cannot count.{' '}
          {extension ? <Link href="/settings#bookmark" className="font-bold underline">Bookmark setup</Link>
            : <>If clicking the bookmark does nothing, your school&apos;s Chrome may block bookmarks like it; use a personal Chrome profile where your school allows it.</>}
        </span>
      </div>
    </div>
  );
}

function Matching({ readerName, grid, roster, matched, saved, refused, onPick, onUnpick, onRefuse, onAddAll, adding }) {
  const [open, setOpen] = useState(false);
  const found = Object.keys(matched.matches).length;
  if (!roster.length) {
    return (
      <div className="rounded-2xl p-4 text-[13.5px]" style={card}>
        <p style={{ color: 'var(--text-dark)' }}>This class has no students yet.</p>
        <p className="text-[12px] mt-1" style={{ color: 'var(--text-light)' }}>
          If your Score Grid shows more than this class, choose the class in IXL&apos;s Students filter first, then click <b>{readerName}</b> again.
        </p>
        <button type="button" disabled={adding} onClick={onAddAll}
          className="mt-2 action-primary px-3 py-1.5 rounded-xl text-[13px] font-extrabold disabled:opacity-60">
          {adding ? 'Adding…' : `Add the ${grid.students.length} students from IXL to this class`}
        </button>
      </div>
    );
  }
  // From the class's side: each of the teacher's students IXL did not find, with IXL's nearly-same name to confirm.
  const asks = nearMatches(matched, saved, refused);
  const asked = new Set(asks.map((a) => a.student_id));
  const rest = matched.unused.filter((r) => !asked.has(r.student_id));
  const label = (r) => r.display_name || `#${r.class_number}`;
  const ixlName = Object.fromEntries(grid.students.map((s) => [s.id, s.name]));
  const byHand = Object.entries(saved)
    .filter(([ixl, sid]) => sid !== 'skip' && matched.matches[ixl] === sid)
    .map(([ixl, sid]) => ({ ixl, student: roster.find((r) => r.student_id === sid) }))
    .filter((p) => p.student && nameKey(label(p.student)) !== nameKey(ixlName[p.ixl]));
  const showRest = open || rest.length <= 4;
  return (
    <div className="rounded-2xl p-4 text-[13.5px]" style={card}>
      <p style={{ color: 'var(--text-dark)' }}>
        <b>{found} of your {roster.length} students</b> found in IXL.
        {matched.unused.length > 0 && <> Lulia pairs a name only when it is spelled the same in both; you pair the rest.</>}
      </p>
      {asks.length > 0 && (
        <ul className="mt-2 space-y-1.5">
          {asks.map((a) => (
            <li key={a.student_id} className="flex flex-wrap items-center gap-2 rounded-xl px-3 py-2"
              style={{ background: '#FFF8E6', border: '1px solid #E8D3A0' }}>
              <span style={{ color: 'var(--text-dark)' }}>
                <b>{a.name}</b> isn&apos;t in IXL by that spelling. IXL has <b>{a.ixl_name}</b>. Same student?
              </span>
              <button type="button" onClick={() => onPick(a.ixl_id, a.student_id)}
                className="action-primary px-2.5 py-1 rounded-lg text-[12.5px] font-extrabold">Yes, same student</button>
              <button type="button" onClick={() => onRefuse(a.student_id, a.ixl_id)}
                className="px-2.5 py-1 rounded-lg text-[12.5px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                No, different students
              </button>
            </li>
          ))}
        </ul>
      )}
      {rest.length > 0 && (
        <div className="mt-2">
          {rest.length > 4 && (
            <button type="button" onClick={() => setOpen(!open)} className="font-extrabold text-[12.5px]" style={{ color: 'var(--coral)' }}>
              {open ? 'Hide' : 'Show'} the {rest.length} students not found in IXL
            </button>
          )}
          {showRest && (
            <ul className="mt-1 space-y-1.5">
              {rest.map((r) => (
                <li key={r.student_id} className="flex flex-wrap items-center gap-2">
                  <span className="min-w-[180px] font-bold" style={{ color: 'var(--text-dark)' }}>{label(r)}</span>
                  <select aria-label={`${label(r)} in IXL`} className="rounded-lg px-2 py-1 text-[12.5px]" style={{ border: '1px solid var(--border)' }}
                    value="" onChange={(e) => { if (e.target.value) onPick(e.target.value, r.student_id); }}>
                    <option value="">Not in this IXL reading</option>
                    {ixlChoicesFor(r, matched).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {byHand.length > 0 && (
        <p className="mt-2 text-[12px]" style={{ color: 'var(--text-light)' }}>
          Paired by you:{' '}
          {byHand.map((p, i) => (
            <span key={p.ixl}>
              {i > 0 && ' · '}{label(p.student)} is {ixlName[p.ixl]} in IXL{' '}
              <button type="button" onClick={() => onUnpick(p.ixl)} className="font-bold underline">Undo</button>
            </span>
          ))}
        </p>
      )}
    </div>
  );
}

function AddFromIxl() {
  const params = useSearchParams();
  const { teacher } = useAuth();
  const { classes, activeClassId, setActiveClassId, loading: classesLoading, teacherId, createClass, updateClass } = useClassContext();
  // The class this page fills is the class open in Lulia, so the tab bar and the page never name two classes (Phase 129).
  // Choosing one here opens it, and a class tab is another way to choose.
  const classId = activeClassId || null;
  const setClassId = setActiveClassId;
  const [grid, setGrid] = useState(null);
  const [support, setSupport] = useState(null);
  const [error, setError] = useState('');
  const [setup, setSetup] = useState(null);
  const [roster, setRoster] = useState([]);
  const [saved, setSaved] = useState({});
  const [refused, setRefused] = useState({});
  const [chosen, setChosen] = useState([]);
  const [rule, setRule] = useState(null);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [result, setResult] = useState(null);
  // A skill already in the gradebook: fill only its Missing and empty cells (late work), or update every score.
  const [keepScores, setKeepScores] = useState(true);
  const [planned, setPlanned] = useState([]);
  const [unit, setUnit] = useState(null);
  const [gradeSet, setGradeSet] = useState(null);
  const [launch, setLaunch] = useState(null);
  const [handoffExpired, setHandoffExpired] = useState(false);
  const extension = launch?.via === 'extension';
  const readerName = extension ? 'the Lulia toolbar icon' : IXL_BOOKMARK_NAME;
  const [anywayFor, setAnywayFor] = useState(null);       // the class and reading the teacher said to add another grade's skills to
  const [chosenFor, setChosenFor] = useState(null);
  const [doneIds, setDoneIds] = useState([]);
  const [memory, setMemory] = useState({ mine: [], hidden: [] });
  const [showMore, setShowMore] = useState(false);
  const [making, setMaking] = useState(false);
  // Each roster request is numbered: an answer that arrives after a newer request (a class switch, a list just saved) is dropped.
  const rosterSeq = useRef(0);
  const openClass = useRef(classId);
  openClass.current = classId;
  const [view, setView] = useState(null);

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

  // The bookmark opened this window: say ready to IXL's page, which then hands over its reading, once.
  useEffect(() => {
    setLaunch({ via: lastReaderMethod(window.localStorage, 'ixl') });
    const timer = window.opener ? window.setTimeout(() => setHandoffExpired(true), 10000) : null;
    try { window.name = 'lulia-ixl'; } catch { /* ignore */ }
    const expires = Date.now() + 60_000;
    function hear(e) {
      if (!window.opener || !IXL_ORIGIN.test(e.origin) || e.source !== window.opener || e.data?.type !== GRID) return;
      if (e.data.via === 'extension' && Date.now() >= expires) return;
      window.clearTimeout(timer);
      window.removeEventListener('message', hear);
      const clean = readGrid(e.data.grid);
      if (!clean) {
        setHandoffExpired(true);
        setError('What came from IXL was not a Score Grid Lulia can read.');
        return;
      }
      setSupport(e.data.via === 'extension' && ['support', 'reteach'].includes(e.data.action) ? e.data.action : null);
      setLaunch(recordReaderLaunch(window.localStorage, 'ixl', e.data));
      setHandoffExpired(false);
      setGrid(clean); setResult(null); setError('');
    }
    window.addEventListener('message', hear);
    if (window.opener) window.opener.postMessage({ type: READY }, '*');
    const expiry = window.setTimeout(() => window.removeEventListener('message', hear), 180_000);
    return () => {
      window.clearTimeout(expiry);
      window.clearTimeout(timer);
      window.removeEventListener('message', hear);
    };
  }, []);

  useEffect(() => {
    if (!classId) return undefined;
    let current = true;
    setSetup(null); setRule(null); setRoster([]); setResult(null); setError('');
    apiFetch(`/api/v1/gradebook/classes/${classId}/ixl`).then((d) => { if (current) { setSetup(d); setRule(d.rule); } })
      .catch((e) => { if (current) setError(plainError(e, "Lulia couldn't load this class's IXL setup. Try again in a moment.")); });
    const seq = ++rosterSeq.current;
    apiFetch(`/api/v1/classes/${classId}/students`)
      .then((d) => { if (seq === rosterSeq.current) setRoster((d.students || []).filter((s) => s.class_number >= 0)); })
      .catch(() => { if (seq === rosterSeq.current) setRoster([]); });
    try { setSaved(JSON.parse(window.localStorage.getItem(matchKey(classId)) || '{}')); } catch { setSaved({}); }
    try { setRefused(JSON.parse(window.localStorage.getItem(notSameKey(classId)) || '{}')); } catch { setRefused({}); }
    return () => { current = false; };
  }, [classId]);

  // For the dates IXL's grid covers: the IXL practice planned in Next Week (a tag), and the unit the class was on
  // (Next Week's chosen standards for those weeks, else the pacing's units, else the current unit) for This unit.
  useEffect(() => {
    setPlanned([]); setUnit(null);
    if (!classId || !grid) return undefined;
    let current = true;
    const dates = grid.start && grid.end ? `?start=${grid.start}&end=${grid.end}` : '';
    apiFetch(`/api/v1/gradebook/classes/${classId}/ixl${dates}`)
      .then((d) => { if (current) { setPlanned(d.planned || []); setUnit(d.unit || null); } })
      .catch(() => { if (current) { setPlanned([]); setUnit(null); } });
    return () => { current = false; };
  }, [classId, grid]);

  // A reading goes to the class that matches its grade and subject: math scores to the math class, science to the
  // science class. Once a reading, and only when the class open now does not match and exactly one does.
  useEffect(() => {
    setChosenFor(null);
    if (!grid || !(classes || []).length) return;
    const fits = classesFor(grid, classes);
    if (fits.some((c) => c.class_id === classId) || fits.length !== 1) return;
    setClassId(fits[0].class_id);
    setChosenFor(fits[0].name);
  }, [grid]); // eslint-disable-line react-hooks/exhaustive-deps

  // The subjects the teacher reads from IXL, and the ones they hid, remembered on this computer: the subject row learns
  // what the teacher teaches from what they do.
  const memoryKey = `lulia.ixl.subjects.${teacherId || 'me'}`;
  useEffect(() => {
    try { setMemory({ mine: [], hidden: [], ...JSON.parse(window.localStorage.getItem(memoryKey) || '{}') }); }
    catch { setMemory({ mine: [], hidden: [] }); }
  }, [memoryKey]);
  function remember(next) {
    setMemory(next);
    try { window.localStorage.setItem(memoryKey, JSON.stringify(next)); } catch { /* private mode */ }
  }
  useEffect(() => {
    const kind = subjectKind(grid?.subject);
    if (!kind) return;
    setMemory((m) => {
      if (m.mine.includes(kind) && !m.hidden.includes(kind)) return m;
      const next = { mine: [...new Set([...m.mine, kind])], hidden: m.hidden.filter((k) => k !== kind) };
      try { window.localStorage.setItem(memoryKey, JSON.stringify(next)); } catch { /* private mode */ }
      return next;
    });
  }, [grid, memoryKey]);

  const matched = useMemo(() => (grid ? matchStudents(grid.students, roster, saved) : null), [grid, roster, saved]);
  const skills = useMemo(() => (grid && matched ? skillChoices(grid, matched.matches, planned, unit?.codes || []) : []),
    [grid, matched, planned, unit]);
  const columnSkills = useMemo(() => new Set((setup?.columns || []).map((c) => c.skill)), [setup]);
  const canUnit = Boolean(unit?.codes?.length && grid?.byStandard);
  const counts = useMemo(() => ({ unit: skills.filter((k) => k.inUnit || k.starred || k.planned).length, all: skills.length }), [skills]);

  // Listed and ticked to begin with: the unit's skills when Lulia knows the unit and IXL's Standards view is on,
  // otherwise everything practised; ticked, what startingTicks says. The list is worked out again whenever a name is
  // matched or Next Week's tags arrive, so once the teacher ticks, unticks or picks a view for this reading in this
  // class, theirs stands: a teacher who left out two of three skills must not find them ticked again.
  const own = useRef({ grid: null, classId: null, ticks: false, view: false });
  function owned() {
    if (own.current.grid !== grid || own.current.classId !== classId) own.current = { grid, classId, ticks: false, view: false };
    return own.current;
  }
  useEffect(() => {
    const mine = owned();
    if (!mine.view) setView(canUnit && skills.some((k) => k.inUnit) ? 'unit' : 'all');
    setChosen((now) => (mine.ticks ? keptTicks(now, skills) : startingTicks(skills, canUnit)));
  }, [skills, canUnit]); // eslint-disable-line react-hooks/exhaustive-deps
  function tick(next) { owned().ticks = true; setChosen(next); }
  function leaveOut(skill) { tick(chosen.filter((x) => x !== skill)); }
  function showList() { document.getElementById('ixl-skills')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }

  async function readFile(file) {
    setError('');
    try { setGrid(gridFromCsv(await file.text())); setResult(null); } catch (e) { setError(plainError(e, 'Lulia could not read that file.')); }
  }

  function keepPicks(next) {
    setSaved(next);
    try { window.localStorage.setItem(matchKey(classId), JSON.stringify(next)); } catch { /* private mode */ }
  }
  function pick(ixlId, studentId) { keepPicks({ ...saved, [ixlId]: studentId || 'skip' }); }
  function unpick(ixlId) { const { [ixlId]: _gone, ...next } = saved; keepPicks(next); }
  function refuse(studentId, ixlId) {
    const next = { ...refused, [studentId]: [...new Set([...(refused[studentId] || []), ixlId])] };
    setRefused(next);
    try { window.localStorage.setItem(notSameKey(classId), JSON.stringify(next)); } catch { /* private mode */ }
  }

  async function addAll() {
    setAdding(true); setError('');
    try {
      const students = grid.students.map((s, i) => ({ class_number: i + 1, display_name: s.name }));
      const d = await apiFetch(`/api/v1/classes/${classId}/students`, { method: 'PUT', body: JSON.stringify({ students }) });
      if (openClass.current !== classId) return;
      rosterSeq.current += 1;
      setRoster((d.students || []).filter((s) => s.class_number >= 0));
    } catch (e) { setError(plainError(e)); } finally { setAdding(false); }
  }

  async function add() {
    setBusy(true); setError('');
    try {
      const body = ixlPayload(grid, shown.map((k) => k.skill), matched.matches, rule,
        anywayFor === `${classId}|${subjectKind(grid.subject)}|${gridGrade(grid)}`, again.length > 0 && keepScores);
      const filled = await apiFetch(`/api/v1/gradebook/classes/${classId}/ixl`, { method: 'PUT', body: JSON.stringify(body) });
      if (openClass.current === classId) {
        setResult(filled);
        // The columns and their marks changed: the table shows what is in the gradebook now.
        const forClass = classId;
        apiFetch(`/api/v1/gradebook/classes/${forClass}/ixl`)
          .then((d) => { if (openClass.current === forClass) setSetup(d); }).catch(() => {});
      }
      const done = [...new Set([...doneIds, classId])];
      setDoneIds(done);
      try { window.sessionStorage.setItem(`lulia.ixl.done.${gridGrade(grid)}`, JSON.stringify(done)); } catch { /* private mode */ }
    } catch (e) { setError(plainError(e)); } finally { setBusy(false); }
  }

  const cls = (classes || []).find((c) => c.class_id === classId);
  const listed = view === 'unit' ? skills.filter((k) => k.inUnit || k.starred || k.planned) : skills;
  // Why This unit cannot be shown yet, in one line, rather than leaving it out without a word.
  const unitBlocked = canUnit ? null : !unit?.codes?.length ? 'units' : grid?.from === 'file' ? 'file' : 'standards';
  const ixlGrade = gridGrade(grid);
  const classGrade = gradeSet || String(cls?.grade_level ?? '').trim().toUpperCase();
  // The grade's classes as one row of buttons: the class this reading fills, the other classes of the same subject
  // (another section), and a button for each other subject that opens IXL's grid on it; the bookmark brings that back
  // here. Each class is ticked once its scores are added in this browser session. With no class for another subject,
  // the subjects IXL offers, so the next step is never a dead end.
  const sameGrade = (c) => ixlGrade && String(c.grade_level ?? '').trim().toUpperCase().replace(/^0+(?=\d)/, '') === ixlGrade;
  const readingKind = subjectKind(grid?.subject);
  const ixlIdFor = (kind) => (grid?.subjects || []).find((x) => subjectKind(x.name) === kind)?.id;
  const gradeClasses = (classes || []).filter((c) => sameGrade(c) && subjectKind(c.subject))
    .map((c) => ({ c, kind: subjectKind(c.subject), ixl: ixlIdFor(subjectKind(c.subject)), done: doneIds.includes(c.class_id),
      here: c.class_id === classId, same: subjectKind(c.subject) === readingKind }))
    .filter((x) => x.same || x.ixl !== undefined);
  const otherSubjectClasses = gradeClasses.filter((x) => !x.same);
  const ixlSubjects = grid?.from === 'page' ? pickSubjects(grid.subjects, memory,
    { classKinds: gradeClasses.map((x) => x.kind), readingKind,
      teaches: (classes || []).map((c) => subjectKind(c.subject)).filter(Boolean) }) : { shown: [], more: [] };
  // The subject being read has no class at this grade: one tap makes it, named and graded from IXL.
  const noClassForReading = Boolean(readingKind && ixlGrade && !gradeClasses.some((x) => x.same));
  // The open class is this subject at another grade (a grade picked in a hurry at sign-up, say): setting its grade comes
  // first, so the teacher does not end up with two math classes. Only the open class, never another one: a teacher of
  // grades 5 and 6 reading grade 6 math with their 5th Math class open would otherwise be told to move it.
  const regradeCandidate = noClassForReading && cls && subjectKind(cls.subject) === readingKind && !sameGrade(cls) ? cls : null;
  async function makeClass() {
    setMaking(true); setError('');
    try {
      const made = await createClass({ name: classNameFor(ixlGrade, readingKind), grade_level: ixlGrade,
        subject: LULIA_SUBJECT[readingKind], school_year: schoolYear() });
      if (made?.class_id) { setClassId(made.class_id); setChosenFor(null); }
    } catch (e) { setError(plainError(e)); } finally { setMaking(false); }
  }
  const subjectMismatch = Boolean(grid?.subject && subjectKind(grid.subject) && subjectKind(cls?.subject)
    && subjectKind(grid.subject) !== subjectKind(cls?.subject));
  // Skills of another subject are never added to a class; another grade's only when the teacher says so (class_fit).
  const misfitKey = `${classId}|${readingKind}|${ixlGrade}`;
  const misplaced = grid && cls ? skillsMisfit(grid.subject, ixlGrade, { ...cls, grade_level: classGrade }, { chosen: anywayFor === misfitKey }) : null;
  const gradeMismatch = !subjectMismatch && Boolean(ixlGrade && classGrade && ixlGrade !== classGrade.replace(/^0+/, ''));

  useEffect(() => {
    if (!ixlGrade) { setDoneIds([]); return; }
    try { setDoneIds(JSON.parse(window.sessionStorage.getItem(`lulia.ixl.done.${ixlGrade}`) || '[]')); } catch { setDoneIds([]); }
  }, [ixlGrade]);

  const pill = 'inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-extrabold';
  const subjectButtons = (onlyNext) => (
    <>
      {gradeClasses.filter((x) => !onlyNext || (!x.same && !x.done)).map((x) => {
        const label = `${x.c.name} · ${IXL_SUBJECT[x.kind] || x.c.subject}`;
        if (x.same && x.here) {
          return <span key={x.c.class_id} className={pill} style={{ background: 'var(--teal)', color: 'white' }}>
            {x.done ? <Check className="w-4 h-4" /> : null}{label}{x.done ? ' · added' : ' · filling now'}</span>;
        }
        if (x.same) {
          return <button key={x.c.class_id} type="button" onClick={() => setClassId(x.c.class_id)} className={pill}
            style={{ background: 'white', border: '2px solid var(--teal)', color: 'var(--text-dark)' }}>
            {x.done ? <Check className="w-4 h-4" style={{ color: 'var(--sage)' }} /> : null}Fill {x.c.name} too</button>;
        }
        return <a key={x.c.class_id} href={scoreGridUrl(x.ixl, grid.grades)} target="lulia-ixl-source" rel="noreferrer" className={pill}
          style={x.done ? { background: 'white', border: '2px solid var(--sage)', color: 'var(--text-dark)' } : { background: 'var(--coral)', color: 'white' }}>
          {x.done ? <Check className="w-4 h-4" style={{ color: 'var(--sage)' }} /> : null}{label}{x.done ? ' · added' : ''}
          {!x.done && <> · open in IXL <ExternalLink className="w-3.5 h-3.5" /></>}</a>;
      })}
      {!onlyNext && noClassForReading && (
        <span className="inline-flex items-center gap-2">
          <span className={pill} style={{ background: 'var(--teal)', color: 'white' }}>{IXL_SUBJECT[readingKind]} · no grade {ixlGrade} class yet</span>
          {regradeCandidate && (
            <button type="button" onClick={setClassGrade} className={`${pill} action-primary`}>
              Set {regradeCandidate.name} to grade {ixlGrade}</button>
          )}
          <button type="button" onClick={makeClass} disabled={making}
            className={`${pill} ${regradeCandidate ? '' : 'action-primary'} disabled:opacity-60`}
            style={regradeCandidate ? { background: 'white', border: '2px solid var(--coral)', color: 'var(--coral)' } : undefined}>
            {making ? 'Making…' : `${regradeCandidate ? 'or make' : 'Make'} a ${classNameFor(ixlGrade, readingKind)} class`}</button>
        </span>
      )}
      {(onlyNext ? ixlSubjects.shown : [...ixlSubjects.shown, ...(showMore ? ixlSubjects.more : [])]).map((x) => (
        <span key={x.id} className="inline-flex items-center rounded-xl" style={{ border: '2px solid var(--coral)' }}>
          <a href={scoreGridUrl(x.id, grid.grades)} target="lulia-ixl-source" rel="noreferrer"
            className="inline-flex items-center gap-1.5 pl-3.5 pr-2 py-1.5 text-[13px] font-extrabold" style={{ color: 'var(--coral)' }}>
            {x.name} · open in IXL <ExternalLink className="w-3.5 h-3.5" /></a>
          {!onlyNext && (
            <button type="button" aria-label={`I don't teach ${x.name}`} title={`I don't teach ${x.name}`}
              onClick={() => remember({ mine: memory.mine.filter((k) => k !== x.kind), hidden: [...new Set([...memory.hidden, x.kind])] })}
              className="px-2 py-1.5 text-[14px] font-extrabold" style={{ color: 'var(--text-light)' }}>×</button>
          )}
        </span>
      ))}
      {!onlyNext && !showMore && ixlSubjects.more.length > 0 && (
        <button type="button" onClick={() => setShowMore(true)} className="text-[12.5px] font-bold underline" style={{ color: 'var(--text-mid)' }}>
          More subjects in your IXL ({ixlSubjects.more.length})</button>
      )}
    </>
  );

  async function setClassGrade() {
    setError('');
    try {
      await updateClass(classId, { grade_level: ixlGrade });
      setGradeSet(ixlGrade);
    } catch (e) { setError(plainError(e)); }
  }
  const shown = skills.filter((k) => chosen.includes(k.skill));
  const forSkill = Object.fromEntries(shown.map((k) => [k.skill, new Set(matched ? studentsFor(k, matched.matches) : [])]));
  const students = matched ? roster.filter((r) => Object.values(matched.matches).includes(r.student_id)) : [];
  const byStudent = matched ? Object.fromEntries(Object.entries(matched.matches).map(([ixl, sid]) => [sid, ixl])) : {};
  const columnOf = Object.fromEntries((setup?.columns || []).map((c) => [c.skill, c]));
  // The ticked skills that already have a column: the choice of filling only Missing and empty cells is about them.
  const again = shown.filter((k) => columnOf[k.skill]);
  const cellFor = (k, r) => readingCell({ cell: k.cells.find((x) => x.id === byStudent[r.student_id]),
    isFor: forSkill[k.skill]?.has(r.student_id), column: columnOf[k.skill], studentId: r.student_id, keepScores, rule });
  // With Only fill, the students who get a score they did not have: named, so the teacher sees who the late work is.
  const lateFills = again.length && keepScores && rule
    ? again.flatMap((k) => students.filter((r) => { const c = cellFor(k, r); return c.kind === 'score' && c.fresh; })
      .map((r) => ({ key: `${k.skill}|${r.student_id}`, name: r.display_name, skill: k, cell: cellFor(k, r) })))
    : [];
  const noQuestions = grid?.from === 'file';
  const longRange = Boolean(grid?.start && grid?.end && (new Date(grid.end) - new Date(grid.start)) / 86400000 > 14);

  if (support && grid) return (
    <section className="mx-auto max-w-xl space-y-4 p-4">
      <h1 className="font-serif text-3xl">{support === 'reteach' ? 'Reteach an IXL skill' : 'Who needs support?'}</h1>
      <label className="block text-sm font-bold">Review this class
        <select value={classId || ''} onChange={e => setClassId(e.target.value)}
          className="mt-1 block w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2">
          {!classId && <option value="">Choose a class</option>}
          {(classes || []).map(c => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
        </select>
      </label>
      {cls ? <SupportFromReport key={classId} intent={support} classroom={cls} grid={grid}
        onImport={() => setSupport(null)} /> : <p>Choose an active class to review your Score Grid.</p>}
    </section>
  );

  return (
    <div className="max-w-5xl mx-auto px-4 py-6 space-y-4">
      <Link href="/grades?view=gradebook" className="inline-flex items-center gap-1 text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> Gradebook
      </Link>
      <header className="flex items-center gap-3 flex-wrap">
        <IxlMark size={28} />
        <h1 className="font-serif text-3xl" style={{ color: 'var(--text-dark)' }}>Add from IXL</h1>
        {grid && (gridGrade(grid) || grid.subject) && (
          <span className="px-3 py-1 rounded-full text-[13px] font-extrabold" style={{ background: 'var(--teal)', color: 'white' }}>
            {[gridGrade(grid) ? `Grade ${gridGrade(grid)}` : null, grid.subject].filter(Boolean).join(' · ')}
          </span>
        )}
        {(classes || []).length > 1 && (
          <select value={classId || ''} onChange={(e) => setClassId(e.target.value)} className="rounded-xl px-3 py-2 text-[13px] font-bold"
            style={{ border: '1px solid var(--border)' }} aria-label="Class">
            {(classes || []).map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
          </select>
        )}
      </header>
      {error && <p role="alert" className="rounded-xl px-3 py-2 text-[13px] font-bold" style={{ background: '#FDECEA', color: '#B42318' }}>{error}</p>}

      {!grid && handoffExpired && <p role="status">Lulia is still waiting for your scores. Close this tab, then return to the Score Grid and click the same Lulia icon or bookmark again.</p>}
      {!grid && <Setup onFile={readFile} extension={extension} />}

      {launch?.via === 'bookmark' && launch.old && !grid?.outdated && <OldBookmark />}

      {grid?.outdated && !extension && (
        <div role="status" className="rounded-2xl p-4 text-[13.5px]" style={{ background: '#FFF4D6', border: '1px solid #E8C877', color: '#5C4300' }}>
          <b>Your {IXL_BOOKMARK_NAME} bookmark is an older version</b>, so it misses some of what Lulia reads now (IXL&apos;s stars and standards).
          Replace it once: <NewestBookmarkLink /> Then click it on your Score Grid again.
        </div>
      )}

      {grid && matched && (
        <>
          <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
            Read from your IXL {grid.from === 'file' ? 'Score Grid file' : 'Score Grid'}
            {grid.subject ? <> (<b>{[ixlGrade ? `grade ${ixlGrade}` : null, grid.subject].filter(Boolean).join(' ')}</b>)</> : null}
            {grid.start && grid.end ? <> for <b>{day(grid.start)} – {day(grid.end)}</b></> : null}
            {cls ? <>, for <b>{cls.name}</b></> : null}.{' '}
            <button type="button" onClick={() => { setGrid(null); setResult(null); }} className="font-bold underline">Start over</button>
          </p>
          {(gradeClasses.length > 1 || otherSubjectClasses.length > 0 || noClassForReading
            || ixlSubjects.shown.length > 0 || ixlSubjects.more.length > 0) && (
            <details className="rounded-2xl p-3 space-y-2" style={card} open={noClassForReading || subjectMismatch || undefined}>
              <summary className="cursor-pointer text-[13px] font-bold">Change class or subject</summary>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13px] font-extrabold mr-1" style={{ color: 'var(--text-dark)' }}>
                  {ixlGrade ? `Grade ${ixlGrade}` : 'Your classes'}:</span>
                {subjectButtons(false)}
              </div>
              <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                An orange button opens that subject&apos;s Score Grid in IXL; click <b>{readerName}</b> there and it comes back to this tab.
                {ixlSubjects.shown.length > 0 ? <> Tap × on a subject you don&apos;t teach and it stays hidden on this computer.</> : null}
                {memory.hidden.length > 0 ? <>{' '}<button type="button" onClick={() => remember({ ...memory, hidden: [] })}
                  className="font-bold underline">Show hidden subjects</button></> : null}
              </p>
            </details>
          )}
          {(subjectMismatch || misplaced) && !roster.length ? (
            <p role="alert" className="text-[13px] rounded-xl px-3 py-2" style={{ background: '#FDECEA', border: '1px solid #C2412D', color: '#8A2416' }}>
              <b>{misplaced?.message || `Nothing was added. Your IXL Score Grid shows ${grid.subject}, and this class is ${cls?.subject}.`}</b> Its students are not added here.{' '}
              {noClassForReading ? <>Use <b>Make a {classNameFor(ixlGrade, readingKind)} class</b> above.</> : <>Choose your {grid.subject} class at the top.</>}
            </p>
          ) : <Matching readerName={readerName} grid={grid} roster={roster} matched={matched} saved={saved} refused={refused}
              onPick={pick} onUnpick={unpick} onRefuse={refuse} onAddAll={addAll} adding={adding} />}

          {roster.length > 0 && (
            <div id="ixl-skills" className="rounded-2xl p-4 space-y-3 scroll-mt-4" style={card}>
              <div className="flex items-baseline gap-3 flex-wrap">
                <h2 className="font-extrabold text-[15px]" style={{ color: 'var(--text-dark)' }}>Which skills?</h2>
                {skills.length > 0 && (
                  <span className="text-[12px] font-bold" style={{ color: 'var(--text-light)' }}>
                    {chosen.length} ticked ·{' '}
                    <button type="button" onClick={() => tick([...new Set([...chosen, ...listed.map((k) => k.skill)])])} className="underline"
                      style={{ color: 'var(--coral)' }}>Tick all shown</button>
                    {' · '}
                    <button type="button" onClick={() => tick([])} className="underline" style={{ color: 'var(--coral)' }}>Clear</button>
                  </span>
                )}
              </div>
              {skills.length > 0 && (
                <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show">
                  {[['unit', canUnit ? `This unit (${counts.unit})` : 'This unit'], ['all', `Everything practised (${counts.all})`]].map(([id, label]) => {
                    const off = id === 'unit' && !canUnit;
                    return (
                      <button key={id} type="button" onClick={() => { if (!off) { owned().view = true; setView(id); } }} aria-pressed={!off && view === id} aria-disabled={off}
                        className={`px-3 py-1.5 rounded-xl text-[12.5px] font-extrabold ${off ? 'cursor-not-allowed opacity-55' : ''}`}
                        style={!off && view === id ? { background: 'var(--coral)', color: 'white' } : { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                        {label}
                      </button>
                    );
                  })}
                </div>
              )}
              {chosenFor && !subjectMismatch && (
                <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                  Lulia chose <b>{chosenFor}</b>, the class that matches IXL&apos;s {[ixlGrade ? `grade ${ixlGrade}` : null, grid.subject].filter(Boolean).join(' ')}.
                  You can choose another class at the top.
                </p>
              )}
              {skills.length > 0 && subjectMismatch && (
                <p className="text-[12.5px] rounded-xl px-3 py-2" style={{ background: '#FFF4D6', color: '#5C4300' }}>
                  This class is <b>{cls?.subject}</b>, but your IXL Score Grid shows <b>{grid.subject}</b>.{' '}
                  {noClassForReading
                    ? <><button type="button" onClick={makeClass} disabled={making} className="font-extrabold underline">
                        Make a {classNameFor(ixlGrade, readingKind)} class</button> for it, or open {cls?.subject} with the buttons above.</>
                    : <>Choose your {grid.subject} class at the top, or open {cls?.subject} with the buttons above.</>}
                </p>
              )}
              {skills.length > 0 && gradeMismatch && !regradeCandidate && (
                <p className="text-[12.5px] rounded-xl px-3 py-2" style={{ background: '#FFF4D6', color: '#5C4300' }}>
                  This class is set to grade {classGrade}, but your IXL Score Grid is grade {ixlGrade}, so its units would not line up.{' '}
                  <button type="button" onClick={setClassGrade} className="font-extrabold underline">Set {cls?.name || 'this class'} to grade {ixlGrade}</button>
                </p>
              )}
              {skills.length > 0 && unitBlocked && (
                <p className="text-[12.5px]" style={{ color: '#5C4300' }}>
                  {unitBlocked === 'units' && <>This unit needs your class&apos;s units:{' '}
                    <Link href="/curriculum" className="font-extrabold underline">add them in Curriculum</Link>, then click{' '}
                    <b>{readerName}</b> again.{gradeSet ? ` The class is grade ${gradeSet} now.` : ''}</>}
                  {unitBlocked === 'standards' && <>This unit needs IXL&apos;s Standards view, once: on the Score Grid, choose{' '}
                    <b>Standards/skill plans › Standards</b> ({standardsOf(teacher?.state_code)}). IXL remembers it. Then click{' '}
                    <b>{readerName}</b> again.</>}
                  {unitBlocked === 'file' && <>To use This unit, open the Score Grid and click <b>{readerName}</b>. The exported file has no standards.</>}
                </p>
              )}
              {skills.length > 0 && (
                <div className="text-[12.5px] space-y-1" style={{ color: 'var(--text-mid)' }}>
                  {canUnit && view === 'unit' && (
                    <p>Skills IXL lines up with {unit.source === 'next_week' ? 'the standards your Week Plan covered in these dates'
                      : unit.source === 'pacing' ? 'the unit your pacing puts in these dates' : 'your current unit'}
                      {unit.names?.length ? <>: <b>{unit.names.join(', ')}</b></> : null}{' '}
                      ({unit.codes.slice(0, 6).join(', ')}{unit.codes.length > 6 ? '…' : ''}).</p>
                  )}
                  {(!canUnit || view === 'all') && <p>Every skill at least one of your students practised in these dates, most practised first.</p>}
                  <p>★ shows a skill starred in IXL now; IXL keeps a star only while it is on, so a skill you have unstarred is still
                    listed, just without ★. Each skill you tick becomes its own column; a student it was for who did not
                    practise it is marked missing.</p>
                  {longRange && <p>These dates are long ({day(grid.start)} – {day(grid.end)}). To grade one assignment, set IXL&apos;s{' '}
                    <b>Date range</b> to its dates and click <b>{readerName}</b> again: the questions then count only those days.</p>}
                </div>
              )}
              {skills.length === 0 ? <p className="text-[13px]">None of this class&apos;s students practised a skill in these dates.</p>
                : listed.length === 0 ? <p className="text-[13px]">No skill in these dates lines up with this unit. Look at Everything practised.</p> : (
                <div className="grid sm:grid-cols-2 gap-1.5 max-h-[260px] overflow-y-auto pr-1">
                  {listed.map((k) => (
                    <label key={k.skill} className="flex items-start gap-2 text-[13px] cursor-pointer rounded-lg px-2 py-1 hover:bg-[var(--cream)]">
                      <input type="checkbox" className="mt-1" checked={chosen.includes(k.skill)}
                        onChange={(e) => tick(e.target.checked ? [...chosen, k.skill] : chosen.filter((x) => x !== k.skill))} />
                      <span>
                        <b style={{ color: 'var(--text-dark)' }}>{k.code} {k.name}</b>
                        <span className="block text-[11.5px]" style={{ color: 'var(--text-light)' }}>
                          {k.suggestedTo > 0 && <b style={{ color: 'var(--teal)' }}>★ Starred in IXL for {k.suggestedTo} · </b>}
                          {k.inUnit && <b style={{ color: 'var(--sage)' }}>{k.unitStandards.join(', ')} · </b>}
                          {k.planned && <b style={{ color: 'var(--teal)' }}>In Week Plan, {day(k.planned.date)} · </b>}
                          {k.count ? <>{k.count} {k.count === 1 ? 'student' : 'students'} · average SmartScore {k.average}</> : 'Nobody has practised it yet'}
                          {columnSkills.has(k.skill) ? ' · already in your gradebook' : ''}
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
              )}

              {rule && (
                <details className="pt-2">
                  <summary className="cursor-pointer text-[13px] font-bold">
                    Full credit at SmartScore {rule.goal}
                    {!noQuestions && rule.questions ? ` or ${rule.questions} questions` : ''}
                    {' · '}{rule.points} points · {KINDS.find(([value]) => value === rule.category)?.[1]}
                    <span className="ml-2 underline">Change grading rules</span>
                  </summary>
                  <div className="mt-2 flex flex-wrap items-end gap-3 text-[12.5px] font-bold" style={{ color: 'var(--text-mid)' }}>
                    <label>Full credit at SmartScore
                      <input type="number" min="1" max="100" value={rule.goal} className={`${field} block mt-1`} style={{ border: '1px solid var(--border)' }}
                        onChange={(e) => setRule({ ...rule, goal: Math.max(1, Math.min(100, Number(e.target.value) || 80)) })} />
                    </label>
                    <label>or after this many questions
                      <input type="number" min="1" max="2000" value={rule.questions || ''} placeholder="Off" disabled={noQuestions}
                        className={`${field} block mt-1 disabled:opacity-50`} style={{ border: '1px solid var(--border)' }}
                        onChange={(e) => setRule({ ...rule, questions: e.target.value ? Math.max(1, Math.min(2000, Number(e.target.value))) : null })} />
                    </label>
                    <label>Points
                      <input type="number" min="1" max="1000" value={rule.points} className={`${field} block mt-1`} style={{ border: '1px solid var(--border)' }}
                        onChange={(e) => setRule({ ...rule, points: Math.max(0.5, Math.min(1000, Number(e.target.value) || 10)) })} />
                    </label>
                    <label>Kind of work
                      <select value={rule.category} className="block mt-1 rounded-lg px-2 py-1.5 text-[13px] font-bold" style={{ border: '1px solid var(--border)' }}
                        onChange={(e) => setRule({ ...rule, category: e.target.value })}>
                        {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                      </select>
                    </label>
                    <span className="text-[11.5px] font-semibold max-w-[300px]" style={{ color: 'var(--text-light)' }}>
                      Otherwise the better of the two: SmartScore 60 of 80 is 75%{rule.questions ? `, 50 of ${rule.questions} questions is ${Math.round(5000 / rule.questions)}%` : ''}.
                      Saved for this class.
                    </span>
                  </div>
                </details>
              )}
            </div>
          )}

          {rule && shown.length > 0 && students.length > 0 && (
            <div className="rounded-2xl overflow-x-auto" style={card}>
              <table className="w-full text-[13px] border-collapse">
                <thead>
                  <tr style={{ background: 'var(--cream)' }}>
                    <th className="text-left px-3 py-2 font-extrabold" style={{ color: 'var(--text-dark)' }}>Student</th>
                    {shown.map((k) => (
                      <th key={k.skill} className="text-left align-top px-3 py-2 font-extrabold min-w-[150px]" style={{ color: 'var(--text-dark)' }}>
                        {k.code} <span className="font-semibold">{k.name}</span>
                        {!result && <span className="block mt-0.5 text-[11.5px] font-bold" style={{ color: 'var(--coral)' }}>
                          {shown.length > 1 && <><button type="button" onClick={() => tick([k.skill])} className="underline"
                            aria-label={`Add only ${k.code} ${k.name}`}>Only this one</button>{' · '}</>}
                          <button type="button" onClick={() => leaveOut(k.skill)} className="underline"
                            aria-label={`Leave out ${k.code} ${k.name}`}>Leave out</button>
                        </span>}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {students.map((r) => (
                    <tr key={r.student_id} style={{ borderTop: '1px solid #F1E8DC' }}>
                      <td className="px-3 py-1.5 font-bold whitespace-nowrap" style={{ color: 'var(--text-dark)' }}>{r.display_name}</td>
                      {shown.map((k) => {
                        const c = k.cells.find((x) => x.id === byStudent[r.student_id]);
                        const will = cellFor(k, r);
                        if (will.kind === 'not_for') {
                          return <td key={k.skill} className="px-3 py-1.5 text-[12px]" style={{ color: 'var(--text-light)' }}>Not starred for them</td>;
                        }
                        if (will.kind === 'stays') {
                          // What is in the gradebook now, and stays: greyed, with who made it.
                          const m = will.mark;
                          const shows = m.status === 'score' ? `${m.points ?? ''}/${columnOf[k.skill]?.points ?? rule.points}`
                            : m.status === 'excused' ? 'Excused' : 'Missing';
                          return (
                            <td key={k.skill} className="px-3 py-1.5" style={{ color: 'var(--text-light)' }}>
                              <b>{shows}</b>
                              <span className="block text-[11px]">{will.typed ? 'yours, kept' : 'already there, kept'}</span>
                            </td>
                          );
                        }
                        if (will.kind === 'missing') return <td key={k.skill} className="px-3 py-1.5 font-extrabold" style={{ color: '#C2412D' }}>Missing</td>;
                        return (
                          <td key={k.skill} className="px-3 py-1.5" title={will.why}
                            style={will.fresh && keepScores ? { background: '#E6F2EF' } : undefined}>
                            <b style={{ color: 'var(--text-dark)' }}>{will.points}/{will.outOf}</b>
                            {will.fresh && <span className="ml-1.5 text-[10.5px] font-extrabold uppercase" style={{ color: 'var(--teal)' }}>New</span>}
                            <span className="block text-[11px]" style={{ color: 'var(--text-light)' }}>
                              {[`SmartScore ${c.score}`, c.questions !== null ? `${c.questions} q` : null, minutes(c.seconds) || null].filter(Boolean).join(' · ')}
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {result ? (
            <div className="rounded-2xl p-4 text-[13.5px]" style={{ ...card, borderColor: 'var(--sage)' }}>
              <p className="font-extrabold flex items-center gap-1.5" style={{ color: 'var(--text-dark)' }}><Check className="w-4 h-4" /> Added to the gradebook</p>
              <ul className="mt-1.5 space-y-0.5" style={{ color: 'var(--text-mid)' }}>
                {result.columns.map((c) => <li key={c.key}>{resultLine(c)}</li>)}
              </ul>
              {otherSubjectClasses.some((x) => !x.done) && (
                <div className="mt-2 rounded-xl px-3 py-2 flex flex-wrap items-center gap-2" style={{ background: 'var(--cream)' }}>
                  <b style={{ color: 'var(--text-dark)' }}>Next:</b>
                  {subjectButtons(true)}
                  <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>then click <b>{readerName}</b> there.</span>
                </div>
              )}
              <Link href="/grades?view=gradebook" className="inline-block mt-2 action-primary px-3 py-1.5 rounded-xl text-[13px] font-extrabold">Open the gradebook</Link>
            </div>
          ) : roster.length > 0 && (
            <div className="space-y-2">
            {misplaced && (
              <p role="alert" className="text-[13px] rounded-xl px-3 py-2" style={{ background: '#FDECEA', border: '1px solid #C2412D', color: '#8A2416' }}>
                <b>{misplaced.message}</b>{' '}
                {misplaced.reason === 'subject' ? <>Choose your {grid.subject} class at the top.</>
                  : <button type="button" onClick={() => setAnywayFor(misfitKey)} className="font-extrabold underline">Add them to {cls?.name} anyway</button>}
              </p>
            )}
            {/* What the button adds, each with an ×, beside it: by now the list of skills is far up the page. */}
            {shown.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5 text-[12.5px]">
                <span className="font-extrabold mr-0.5" style={{ color: 'var(--text-dark)' }}>
                  {shown.length === 1 ? 'Adding' : `Adding ${shown.length}, a column each`}:</span>
                {shown.map((k) => (
                  <span key={k.skill} className="inline-flex items-center gap-0.5 rounded-full pl-2.5 pr-1 py-0.5 font-bold"
                    style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
                    {k.code} {k.name}
                    <button type="button" onClick={() => leaveOut(k.skill)} aria-label={`Leave out ${k.code} ${k.name}`} title="Leave this skill out"
                      className="w-5 h-5 rounded-full inline-flex items-center justify-center hover:bg-[var(--cream)]" style={{ color: 'var(--text-mid)' }}>
                      <X className="w-3.5 h-3.5" /></button>
                  </span>
                ))}
                <button type="button" onClick={showList} className="font-bold underline ml-1" style={{ color: 'var(--coral)' }}>Choose other skills</button>
              </div>
            ) : skills.length > 0 && (
              <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                No skill is ticked.{' '}
                <button type="button" onClick={showList} className="font-bold underline" style={{ color: 'var(--coral)' }}>Tick the ones to add</button>{' '}
                under Which skills?
              </p>
            )}
            {again.length > 0 && (
              <fieldset className="rounded-xl px-3 py-2.5 text-[13px] space-y-1.5" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                <legend className="sr-only">For skills already in your gradebook</legend>
                <p className="font-extrabold" style={{ color: 'var(--text-dark)' }}>
                  {again.length === 1 ? <>{again[0].code} {again[0].name} is already in your gradebook.</>
                    : <>{again.length} of these skills are already in your gradebook.</>}
                </p>
                <label className="flex items-start gap-2 cursor-pointer">
                  <input type="radio" name="ixl-again" className="mt-1" checked={keepScores} onChange={() => setKeepScores(true)} />
                  <span style={{ color: 'var(--text-mid)' }}>
                    <b style={{ color: 'var(--text-dark)' }}>Only fill students marked Missing or with no score</b>, for work done late.
                    Every score already there stays as it is.
                    {keepScores && rule && (
                      <span className="block mt-0.5" style={{ color: 'var(--text-dark)' }}>
                        {lateFills.length === 0 ? 'Nobody without a score has practised it in these dates yet, so nothing would change.'
                          : <>This fills {lateFills.length}: {lateFills.map((f) => `${f.name} (${f.cell.points}/${f.cell.outOf}`
                            + `${again.length > 1 ? `, ${f.skill.code}` : ''})`).join(', ')}.</>}
                      </span>
                    )}
                  </span>
                </label>
                <label className="flex items-start gap-2 cursor-pointer">
                  <input type="radio" name="ixl-again" className="mt-1" checked={!keepScores} onChange={() => setKeepScores(false)} />
                  <span style={{ color: 'var(--text-mid)' }}>
                    <b style={{ color: 'var(--text-dark)' }}>Update every score</b> from this reading. A score you typed yourself is never changed.
                  </span>
                </label>
              </fieldset>
            )}
            <div className="flex items-center gap-3">
              <button type="button" onClick={add} disabled={busy || !shown.length || !students.length || !rule || subjectMismatch || !!misplaced}
                className="action-primary px-4 py-2 rounded-xl text-[14px] font-extrabold disabled:opacity-60 inline-flex items-center gap-2">
                {busy && <Loader2 className="w-4 h-4 animate-spin" />}
                {again.length === shown.length && shown.length > 0
                  ? `Update ${shown.length === 1 ? 'its column' : `${shown.length} columns`} in the gradebook`
                  : `Add ${shown.length} ${shown.length === 1 ? 'skill' : 'skills'} to the gradebook`}
              </button>
              {again.length === 0 && (
                <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                  Reading the same skill again updates its column. A score you typed yourself is never changed.
                </span>
              )}
            </div>
            </div>
          )}
        </>
      )}
      <p className="text-[11px]" style={{ color: 'var(--text-light)' }}>
        IXL is a trademark of IXL Learning. Lulia reads your Score Grid in your own browser; no student&apos;s name is sent to an AI.
      </p>
    </div>
  );
}

export default function AddFromIxlPage() {
  const { teacher } = useAuth();
  return teacher?.onboarding_complete ?
    <Suspense fallback={<div className="p-6"><Loader2 className="w-5 h-5 animate-spin" /></div>}>
      <AddFromIxl key={teacher.teacher_id} />
    </Suspense> : null;
}
