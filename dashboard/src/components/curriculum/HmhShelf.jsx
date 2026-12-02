'use client';
// The HMH tab of Curriculum (Phase 124): everything the 🟧 Lulia bookmark saved for the class. Since Phase 132 it reads like
// the state's tab: the lessons of the class's own grade first, each with the standard it teaches, and a click opens it to make
// something. Lessons the state teaches in another grade are kept, folded, and say so.
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { BookOpen, CalendarDays, Check, ChevronDown, ChevronRight, ExternalLink, Loader2, Search, Sparkles } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { stateName } from '@/lib/usStates';
import HmhPlanDialog from './HmhPlanDialog';
import { byProgram, currentUnitKey, daysText, fitLine, gradeName, lastRead, searchUnits, sharedLabels, summaryLine, todayHere, unitHeading, unitTaught, unitsIn, unmatched } from '@/lib/hmhShelf.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };
const mid = { color: 'var(--text-mid)' };
const dark = { color: 'var(--text-dark)' };

function Lesson({ lesson, today, onOpenLesson }) {
  const days = daysText(lesson.days, today);
  const [first, ...more] = lesson.standards;
  const away = lesson.place === 'other' ? lesson.grades.map(gradeName).filter(Boolean).join(' and ') : '';
  const parts = [lesson.book_pages && `Student book pp. ${lesson.book_pages}`, lesson.sheets > 0 && `${lesson.sheets} made`,
    ...lesson.pieces.map((p) => `${p.title} (${p.component}${p.kind === 'online' ? ', online' : ''})`)].filter(Boolean);
  return (
    <li className="py-3 flex flex-wrap items-start gap-3" style={{ borderTop: '1px solid var(--border)' }}>
      <div className="flex-1 min-w-[220px]">
        <button type="button" onClick={() => onOpenLesson(lesson.key)} className="text-left rounded-lg -mx-1 px-1 text-[13.5px]" style={dark}>
          {first && (
            <span className="inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-[12px] font-bold mr-2" style={{ background: first.taught ? '#CFE5DA' : '#E6F0EC' }}>
              {first.taught && <Check className="w-3 h-3" aria-hidden="true" />}{first.code}{first.taught && <span className="sr-only"> taught</span>}
            </span>
          )}
          <span className="font-extrabold underline underline-offset-2">{[lesson.label, lesson.title].filter(Boolean).join(' · ')}</span>
          {away && <span className="ml-2 rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: 'var(--amber-bg, #FEF3C7)' }}>{away}</span>}
        </button>
        {first?.description && (
          <p className="text-[12.5px] mt-0.5" style={mid}>{first.description}{more.length > 0 && ` Also ${more.map((s) => s.code).join(', ')}.`}</p>
        )}
        {days && (
          <p className="mt-0.5 inline-flex items-center gap-1.5 text-[12.5px] font-bold" style={{ color: '#2F6B4F' }}>
            <CalendarDays className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> {days}
          </p>
        )}
        {lesson.i_can && <p className="text-[12.5px] mt-0.5" style={mid}>{lesson.i_can}</p>}
        <p className="text-[12.5px] mt-0.5" style={mid}>
          {parts.join(' · ')}{parts.length > 0 && lesson.hmh_url && ' · '}
          {lesson.hmh_url && (
            <a href={lesson.hmh_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
              Open in HMH <ExternalLink className="w-3 h-3" aria-hidden="true" />
            </a>
          )}
        </p>
      </div>
      <button type="button" onClick={() => onOpenLesson(lesson.key)} aria-label={`Make something for ${lesson.title}`}
        className="shrink-0 inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-[12.5px] font-bold" style={{ background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
        <Sparkles className="w-3.5 h-3.5" aria-hidden="true" /> Make
      </button>
    </li>
  );
}

function Unit({ unit, heading, open, onToggle, current, today, onOpenLesson }) {
  const { total, taught } = unitTaught(unit);
  const panel = `hmh-unit-${[unit.key, unit.place].join('-').replace(/[^A-Za-z0-9]+/g, '-')}`;
  return (
    <section className="rounded-2xl overflow-hidden" style={{ ...card, ...(current ? { border: '2px solid var(--coral)' } : {}) }}>
      <h4>
        <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={panel} className="w-full flex items-center gap-3 p-4 text-left">
          <span className="flex-1 min-w-0">
            <span className="block text-[15px] font-bold" style={dark}>
              {heading.title}
              {current && <span className="ml-2 align-middle rounded-full px-2 py-0.5 text-[10.5px] font-extrabold uppercase" style={{ background: 'rgba(216,108,82,0.14)', color: '#8A2416' }}>Where you are now</span>}
            </span>
            <span className="block text-[12.5px]" style={mid}>
              {[heading.under, `${unit.lessons.length} ${unit.lessons.length === 1 ? 'lesson' : 'lessons'}`, total > 0 && `${taught} of ${total} standards taught`].filter(Boolean).join(' · ')}
            </span>
          </span>
          {open ? <ChevronDown className="w-4 h-4 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-4 h-4 shrink-0" aria-hidden="true" />}
        </button>
      </h4>
      <div id={panel} hidden={!open} className="px-4 pb-2">
        {open && <ul>{unit.lessons.map((lesson) => <Lesson key={lesson.key} lesson={lesson} today={today} onOpenLesson={onOpenLesson} />)}</ul>}
      </div>
    </section>
  );
}

/** Units under their program and discipline. */
function Units({ units, shared, today, currentKey, isOpen, onToggle, onOpenLesson }) {
  return byProgram(units).map((program) => (
    <section key={program.name} aria-label={program.name} className="space-y-3">
      <h3 className="font-serif text-[18px]" style={dark}>{program.name}</h3>
      {program.groups.map((group) => (
        <div key={group.name} className="space-y-3">
          {group.name && <h4 className="text-[14px] font-extrabold" style={mid}>{group.name}</h4>}
          {group.units.map((unit) => (
            <Unit key={`${unit.key}|${unit.place}`} unit={unit} heading={unitHeading(unit, shared)} today={today} current={unit.key === currentKey}
              open={isOpen(unit)} onOpenLesson={onOpenLesson} onToggle={() => onToggle(unit)} />
          ))}
        </div>
      ))}
    </section>
  ));
}

/** `shelf` is GET /textbook/classes/{id}/shelf, null while it loads; `error` is set when it did not load. `onShelf` takes a new one. */
export default function HmhShelf({ classId, className, shelf, error, onRetry, onOpenLesson, onShelf, onPlanned }) {
  const [planning, setPlanning] = useState(false);
  const [query, setQuery] = useState('');
  const [toggled, setToggled] = useState({});
  const [folded, setFolded] = useState({});
  const [matching, setMatching] = useState(false);
  const [matchNote, setMatchNote] = useState('');
  const here = useRef(true);
  const addHref = `/curriculum/hmh?class=${classId}`;
  const open = shelf?.fit?.open || 0;

  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);

  async function matchNow() {
    setMatching(true); setMatchNote('');
    try {
      const got = await apiFetch(`/api/v1/textbook/classes/${classId}/standards/match`, { method: 'POST' });
      if (!here.current) return;
      if (got.note) setMatchNote(got.note);
      onShelf(got.shelf);
    } catch {
      if (here.current) setMatchNote('Lulia couldn’t match your HMH lessons to standards just now.');
    } finally {
      if (here.current) setMatching(false);
    }
  }

  // Asked once, by itself, for the lessons nobody has matched: the answers are kept. After that it is the teacher's tap.
  useEffect(() => {
    if (!open || !shelf.can_match || matching) return;
    const key = `lulia.hmh.matched.${classId}`;
    try {
      if (window.sessionStorage.getItem(key) === String(shelf.totals.lessons)) return;
      window.sessionStorage.setItem(key, String(shelf.totals.lessons));
    } catch { /* private mode: asked each time */ }
    matchNow();
  }, [classId, open, shelf?.can_match]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!shelf) {
    return error ? (
      <div role="alert" className="rounded-card p-5" style={{ background: 'var(--red-bg, #FEF2F2)', border: '1px solid var(--border)' }}>
        <p className="text-[14px] font-bold" style={{ color: 'var(--red, #B91C1C)' }}>Lulia couldn’t load this class’s HMH lessons.</p>
        <p className="text-[13px] mt-1" style={mid}>Everything you saved is still there.</p>
        <button type="button" onClick={onRetry} className="action-secondary mt-3 px-4 py-2 rounded-xl text-[13px] font-semibold">Try again</button>
      </div>
    ) : (
      <p role="status" className="inline-flex items-center gap-2 text-[14px] py-8" style={mid}>
        <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Loading this class’s HMH lessons…
      </p>
    );
  }

  if (!shelf.units.length) {
    return (
      <div className="rounded-card p-8 text-center" style={card}>
        <BookOpen className="w-9 h-9 mx-auto mb-3" style={{ color: 'var(--coral)' }} aria-hidden="true" />
        <h2 className="font-serif text-[22px] mb-2" style={dark}>No HMH lessons for {className || 'this class'} yet</h2>
        <p className="text-[14px] mb-5 max-w-md mx-auto" style={mid}>
          If you teach from HMH (Into Math, Into Science), the 🟧 Lulia bookmark saves your lessons here: each one’s link, I Can,
          standards and student book pages.
        </p>
        <Link href={addHref} className="action-primary inline-block px-6 py-3 rounded-xl font-semibold text-[14px]">Add from HMH</Link>
      </div>
    );
  }

  const state = shelf.state_code ? stateName(shelf.state_code) : 'your state';
  const today = todayHere();
  const shared = sharedLabels(shelf.units);
  const currentKey = currentUnitKey(shelf.units, today);
  const searching = query.trim().length > 0;
  const shown = searchUnits(shelf.units, query);
  const plainList = unmatched(shelf.fit);
  const placed = (place) => unitsIn(shown, place).map((unit) => ({ ...unit, place }));
  const own = placed('own');
  const firstKey = (plainList ? shelf.units[0] : unitsIn(shelf.units, 'own')[0])?.key;
  const mark = (unit) => `${unit.key}|${unit.place || ''}`;
  const isOpen = (unit) => searching || (toggled[mark(unit)] ?? unit.key === (currentKey || firstKey));
  const main = plainList ? shown.map((unit) => ({ ...unit, place: '' })) : own;
  const allOpen = main.length > 0 && main.every(isOpen);
  const units = (list) => <Units units={list} shared={shared} today={today} currentKey={currentKey} isOpen={isOpen} onOpenLesson={onOpenLesson}
    onToggle={(unit) => setToggled((now) => ({ ...now, [mark(unit)]: !isOpen(unit) }))} />;
  const read = lastRead(shelf.last_read);
  const { to_check: toCheck, lessons: calendarLessons } = shelf.calendar;
  const planned = shelf.plan.keys.length;

  const fold = (place, title, about) => {
    const list = placed(place);
    const count = list.reduce((n, u) => n + u.lessons.length, 0);
    if (!count) return null;
    const isFolded = !searching && !folded[place];
    return (
      <section className="space-y-3">
        <h2>
          <button type="button" aria-expanded={!isFolded} disabled={searching} onClick={() => setFolded((now) => ({ ...now, [place]: !now[place] }))}
            className="w-full flex items-center gap-2 text-left rounded-xl px-4 py-3" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
            <span className="flex-1">
              <span className="block text-[14px] font-extrabold" style={dark}>{title} ({count})</span>
              <span className="block text-[12.5px]" style={mid}>{about}</span>
            </span>
            {isFolded ? <ChevronRight className="w-4 h-4 shrink-0" aria-hidden="true" /> : <ChevronDown className="w-4 h-4 shrink-0" aria-hidden="true" />}
          </button>
        </h2>
        {!isFolded && units(list)}
      </section>
    );
  };

  return (
    <div className="space-y-4">
      <div className="rounded-card p-5" style={card}>
        <p className="text-[15px] font-bold" style={dark}>{plainList ? summaryLine(shelf.totals) : `${shelf.totals.lessons} lessons · ${fitLine(shelf.fit, shelf.class_grade, state)}`}</p>
        <p className="text-[13px] mt-0.5" style={mid}>
          {read && `Last read from HMH ${read}. `}
          {shelf.plan.from === 'hmh' && planned > 0 ? `My Plan follows ${planned} of these lessons, and Next Week offers the next ones not taught.`
            : calendarLessons > 0 ? 'Next Week uses these on the days your calendar is matched to them.'
              : 'Open a lesson to make something for it, or choose the lessons you will teach and Next Week plans from them.'}
        </p>
        {matching && <p role="status" className="text-[13px] mt-2 inline-flex items-center gap-2" style={mid}><Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Matching {open} {open === 1 ? 'lesson' : 'lessons'} to {state}’s standards. This takes about a minute, once.</p>}
        {!matching && open > 0 && shelf.can_match && (
          <p className="text-[13px] mt-2" style={mid}>{matchNote || `${open} ${open === 1 ? 'lesson is' : 'lessons are'} not matched to ${state}’s standards yet.`}{' '}
            <button type="button" onClick={matchNow} className="font-bold underline underline-offset-2">Match now</button></p>
        )}
        {!matching && open > 0 && !shelf.can_match && <p className="text-[13px] mt-2" style={mid}>Lulia doesn’t have {state}’s standards for this class, so the lessons are listed as HMH has them.</p>}
        <div className="mt-3 flex flex-wrap gap-2">
          {(shelf.plan.from === 'hmh' || (!shelf.plan.from && !calendarLessons)) && (
            <button type="button" onClick={() => setPlanning(true)} className={`${planned ? 'action-secondary' : 'action-primary'} px-4 py-2 rounded-xl text-[13px] font-bold`}>
              {planned ? 'Change the lessons in My Plan' : 'Plan from these lessons'}
            </button>
          )}
          {toCheck > 0 && (
            <Link href={addHref} className="action-primary px-4 py-2 rounded-xl text-[13px] font-bold">
              Match {toCheck} calendar {toCheck === 1 ? 'lesson' : 'lessons'}
            </Link>
          )}
          <Link href={addHref} className="action-secondary px-4 py-2 rounded-xl text-[13px] font-bold">Read more from HMH</Link>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <label className="flex-1 min-w-[220px] flex items-center gap-2 rounded-xl px-3 py-2" style={{ background: 'white', border: '1px solid var(--border)' }}>
          <Search className="w-4 h-4 shrink-0" style={mid} aria-hidden="true" />
          <span className="sr-only">Find an HMH lesson</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a lesson, standard or I Can"
            className="w-full bg-transparent text-[14px] outline-none" style={dark} />
        </label>
        {!searching && main.length > 1 && (
          <button type="button" onClick={() => setToggled((now) => ({ ...now, ...Object.fromEntries(main.map((u) => [mark(u), !allOpen])) }))}
            className="text-[13px] font-bold underline underline-offset-2" style={mid}>
            {allOpen ? 'Close all units' : 'Open all units'}
          </button>
        )}
      </div>
      {searching && <p role="status" className="text-[13px]" style={mid}>
        {shown.length ? `${shown.reduce((n, u) => n + u.lessons.length, 0)} of ${shelf.totals.lessons} lessons` : 'No HMH lesson of this class has those words.'}
      </p>}

      {plainList ? units(main) : (
        <>
          <h2 className="font-serif text-[20px]" style={dark}>{state} {gradeName(shelf.class_grade)}</h2>
          {own.length ? units(own) : <p className="text-[13.5px]" style={mid}>{searching ? `None of these is ${state} ${gradeName(shelf.class_grade)}.` : `Lulia found no lesson of this book that ${state} teaches in ${gradeName(shelf.class_grade)}.`}</p>}
          {fold('open', 'Not matched yet', `Lulia has not found ${state}’s standards for these.`)}
          {fold('other', `${state} teaches these in other grades`, 'You can still make something for one. Lulia keeps it at your class’s level.')}
          {fold('none', `No ${state} standard`, 'Engineering, science practices, projects and reviews.')}
        </>
      )}
      <p className="text-[12px]" style={mid}>If HMH asks you to sign in, open HMH through Clever first, then press Open in HMH again.</p>
      {planning && (
        <HmhPlanDialog classId={classId} className={className} shelf={shelf} onClose={() => setPlanning(false)}
          onSaved={(next) => { setPlanning(false); onPlanned(next); }} />
      )}
    </div>
  );
}
