'use client';
// The HMH tab of Curriculum (Phase 124): everything the 🟧 Lulia bookmark saved for the class, in the book's own order.
// It shows what is stored and changes nothing; the bookmark and the calendar's matches stay on Add from HMH.
import { useState } from 'react';
import HmhPlanDialog from './HmhPlanDialog';
import Link from 'next/link';
import { BookOpen, CalendarDays, Check, ChevronDown, ChevronRight, ExternalLink, Loader2, Search } from 'lucide-react';
import { byProgram, currentUnitKey, daysText, lastRead, searchUnits, summaryLine, todayHere, unitName, unitTaught } from '@/lib/hmhShelf.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function Code({ code, taught, faint, onOpen }) {
  return (
    <button type="button" onClick={() => onOpen(code)} title={taught ? `${code}: you marked it as taught` : faint ? `${code}: another grade, for review` : code}
      className="inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-[11.5px] font-bold mr-1 mb-1"
      style={faint && !taught ? { background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }
        : { background: taught ? '#CFE5DA' : '#E6F0EC', border: '1px solid transparent', color: 'var(--text-dark)' }}>
      {taught && <Check className="w-3 h-3" aria-hidden="true" />}{code}{taught && <span className="sr-only"> taught</span>}
    </button>
  );
}

function Lesson({ lesson, today, onOpen }) {
  const days = daysText(lesson.days, today);
  const parts = [lesson.book_pages && `Student book pp. ${lesson.book_pages}`,
    ...lesson.pieces.map((p) => `${p.title} (${p.component}${p.kind === 'online' ? ', online' : ''})`)].filter(Boolean);
  return (
    <li className="py-2.5 text-[13.5px]" style={{ borderTop: '1px solid var(--border)' }}>
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-extrabold" style={{ color: 'var(--text-dark)' }}>{lesson.label || 'Lesson'}</span>
        <span style={{ color: 'var(--text-dark)' }}>{lesson.title}</span>
        {lesson.hmh_url && (
          <a href={lesson.hmh_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[12px] font-bold underline underline-offset-2"
            style={{ color: 'var(--coral)' }}>
            Open in HMH <ExternalLink className="w-3 h-3" aria-hidden="true" />
          </a>
        )}
      </div>
      {days && (
        <p className="mt-0.5 inline-flex items-center gap-1.5 text-[12.5px] font-bold" style={{ color: '#2F6B4F' }}>
          <CalendarDays className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> {days}
        </p>
      )}
      {lesson.i_can && <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{lesson.i_can}</p>}
      {parts.length > 0 && <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{parts.join(' · ')}</p>}
      {lesson.standards_read ? (
        <div className="mt-1">
          {lesson.target_standards.map((s) => <Code key={s.code} {...s} onOpen={onOpen} />)}
          {lesson.review_standards.map((s) => <Code key={s.code} {...s} faint onOpen={onOpen} />)}
          {!lesson.target_standards.length && !lesson.review_standards.length && (
            <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>HMH lists no standards Lulia knows for this class.</span>
          )}
        </div>
      ) : (
        <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
          {lesson.book_only ? 'From your student book. Its HMH page has not been read.' : 'I Can and standards not read yet.'}
        </p>
      )}
    </li>
  );
}

function Unit({ unit, open, onToggle, current, today, onOpen }) {
  const { total, taught } = unitTaught(unit);
  const panel = `hmh-unit-${unit.key.replace(/[^A-Za-z0-9]+/g, '-')}`;
  return (
    <section className="rounded-2xl overflow-hidden" style={{ ...card, ...(current ? { border: '2px solid var(--coral)' } : {}) }}>
      <h4>
        <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={panel} className="w-full flex items-center gap-3 p-4 text-left">
          <span className="flex-1 min-w-0">
            <span className="block text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>
              {unitName(unit)}
              {current && <span className="ml-2 align-middle rounded-full px-2 py-0.5 text-[10.5px] font-extrabold uppercase" style={{ background: 'rgba(216,108,82,0.14)', color: '#8A2416' }}>Where you are now</span>}
            </span>
            <span className="block text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
              {unit.lessons.length} {unit.lessons.length === 1 ? 'lesson' : 'lessons'}{total > 0 && ` · ${taught} of ${total} standards taught`}
            </span>
          </span>
          {open ? <ChevronDown className="w-4 h-4 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-4 h-4 shrink-0" aria-hidden="true" />}
        </button>
      </h4>
      <div id={panel} hidden={!open} className="px-4 pb-2">
        {open && <ul>{unit.lessons.map((lesson) => <Lesson key={lesson.key} lesson={lesson} today={today} onOpen={onOpen} />)}</ul>}
      </div>
    </section>
  );
}

/** `shelf` is GET /textbook/classes/{id}/shelf, null while it loads; `error` is set when it did not load. */
export default function HmhShelf({ classId, className, shelf, error, onRetry, onOpen, onPlanned }) {
  const [planning, setPlanning] = useState(false);
  const [query, setQuery] = useState('');
  const [toggled, setToggled] = useState({});
  const addHref = `/curriculum/hmh?class=${classId}`;

  if (!shelf) {
    return error ? (
      <div role="alert" className="rounded-card p-5" style={{ background: 'var(--red-bg, #FEF2F2)', border: '1px solid var(--border)' }}>
        <p className="text-[14px] font-bold" style={{ color: 'var(--red, #B91C1C)' }}>Lulia couldn’t load this class’s HMH lessons.</p>
        <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>Everything you saved is still there.</p>
        <button type="button" onClick={onRetry} className="action-secondary mt-3 px-4 py-2 rounded-xl text-[13px] font-semibold">Try again</button>
      </div>
    ) : (
      <p role="status" className="inline-flex items-center gap-2 text-[14px] py-8" style={{ color: 'var(--text-mid)' }}>
        <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Loading this class’s HMH lessons…
      </p>
    );
  }

  if (!shelf.units.length) {
    return (
      <div className="rounded-card p-8 text-center" style={card}>
        <BookOpen className="w-9 h-9 mx-auto mb-3" style={{ color: 'var(--coral)' }} aria-hidden="true" />
        <h2 className="font-serif text-[22px] mb-2" style={{ color: 'var(--text-dark)' }}>No HMH lessons for {className || 'this class'} yet</h2>
        <p className="text-[14px] mb-5 max-w-md mx-auto" style={{ color: 'var(--text-mid)' }}>
          If you teach from HMH (Into Math, Into Science), the 🟧 Lulia bookmark saves your lessons here: each one’s link, I Can,
          standards and student book pages.
        </p>
        <Link href={addHref} className="action-primary inline-block px-6 py-3 rounded-xl font-semibold text-[14px]">Add from HMH</Link>
      </div>
    );
  }

  const today = todayHere();
  const currentKey = currentUnitKey(shelf.units, today);
  const searching = query.trim().length > 0;
  const shown = searchUnits(shelf.units, query);
  const isOpen = (unit) => searching || (toggled[unit.key] ?? unit.key === (currentKey || shelf.units[0].key));
  const allOpen = shown.every(isOpen);
  const read = lastRead(shelf.last_read);
  const { to_check: toCheck, lessons: calendarLessons } = shelf.calendar;
  const planned = shelf.plan.keys.length;

  return (
    <div className="space-y-4">
      <div className="rounded-card p-5" style={card}>
        <p className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{summaryLine(shelf.totals)}</p>
        <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
          {read && `Last read from HMH ${read}. `}
          {shelf.plan.from === 'hmh' && planned > 0 ? `My Plan follows ${planned} of these lessons, and Next Week offers the next ones not taught.`
            : calendarLessons > 0 ? 'Next Week uses these on the days your calendar is matched to them.'
              : 'This class has no lesson calendar. Choose the lessons you will teach, and Next Week plans from them.'}
        </p>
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
          <Search className="w-4 h-4 shrink-0" style={{ color: 'var(--text-mid)' }} aria-hidden="true" />
          <span className="sr-only">Find an HMH lesson</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a lesson, standard or I Can"
            className="w-full bg-transparent text-[14px] outline-none" style={{ color: 'var(--text-dark)' }} />
        </label>
        {!searching && shelf.units.length > 1 && (
          <button type="button" onClick={() => setToggled(Object.fromEntries(shelf.units.map((u) => [u.key, !allOpen])))}
            className="text-[13px] font-bold underline underline-offset-2" style={{ color: 'var(--text-mid)' }}>
            {allOpen ? 'Close all units' : 'Open all units'}
          </button>
        )}
      </div>
      {searching && <p role="status" className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
        {shown.length ? `${shown.reduce((n, u) => n + u.lessons.length, 0)} of ${shelf.totals.lessons} lessons` : 'No HMH lesson of this class has those words.'}
      </p>}

      {byProgram(shown).map((program) => (
        <section key={program.name} aria-label={program.name} className="space-y-3">
          <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>{program.name}</h2>
          {program.groups.map((group) => (
            <div key={group.name} className="space-y-3">
              {group.name && <h3 className="text-[14px] font-extrabold" style={{ color: 'var(--text-mid)' }}>{group.name}</h3>}
              {group.units.map((unit) => (
                <Unit key={unit.key} unit={unit} today={today} current={unit.key === currentKey} open={isOpen(unit)} onOpen={onOpen}
                  onToggle={() => setToggled((now) => ({ ...now, [unit.key]: !isOpen(unit) }))} />
              ))}
            </div>
          ))}
        </section>
      ))}
      <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>If HMH asks you to sign in, open HMH through Clever first, then press Open in HMH again.</p>
      {planning && (
        <HmhPlanDialog classId={classId} className={className} shelf={shelf} onClose={() => setPlanning(false)}
          onSaved={(next) => { setPlanning(false); onPlanned(next); }} />
      )}
    </div>
  );
}
