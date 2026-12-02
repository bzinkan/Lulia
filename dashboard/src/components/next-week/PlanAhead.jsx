'use client';

// Planning ahead (Phase 144): up to four weeks of lessons, each across its days, with − / + for a lesson's length.
// Only lessons are planned ahead. A week's plan and sheets are made one week at a time, after the check-in for the
// week before, so what is made follows what really happened.

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Loader2, Minus, Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import {
  MAX_WEEKS, MATERIAL_CHIPS, breaksLine, chipsFor, dayOf, daysText, endsLesson, isWaiting, lessonColour, longDay, shortDay,
  startsRow, stepDays, suggestionLine, summaryLine, weekState,
} from '@/lib/planAhead.mjs';

const HATCH = 'repeating-linear-gradient(45deg, var(--cream), var(--cream) 7px, #F2E8D9 7px, #F2E8D9 14px)';
const TONES = {
  good: { background: '#E7F3EC', color: '#2F7A50' },
  busy: { background: '#FDF3D7', color: '#8A6A12' },
  bad: { background: '#FDECEA', color: '#B23A2B' },
  quiet: { background: 'var(--cream)', color: 'var(--text-mid)' },
};

function Chip({ kind, letter, label, colour, made }) {
  return (
    <span title={label} aria-label={label} className="inline-flex items-center justify-center rounded-md text-[10px] font-extrabold"
      style={{ minWidth: letter.length > 1 ? 24 : 18, height: 18, padding: '0 3px', ...(made
        ? { background: colour, color: 'white' }
        : { border: `1px dashed ${colour}`, color: colour, background: 'white' }) }}>
      {letter}
    </span>
  );
}

function Stepper({ total, disabled, onStep, label }) {
  return (
    <span className="inline-flex items-center gap-1.5" onClick={event => event.stopPropagation()}>
      <button type="button" disabled={disabled || total <= 1} onClick={() => onStep(-1)} aria-label={`One fewer day for ${label}`}
        className="w-6 h-6 inline-flex items-center justify-center rounded-md disabled:opacity-40"
        style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
        <Minus className="w-3 h-3" />
      </button>
      <span className="text-[12px] font-bold whitespace-nowrap" style={{ color: 'var(--text-dark)' }}>{daysText(total)}</span>
      <button type="button" disabled={disabled} onClick={() => onStep(1)} aria-label={`One more day for ${label}`}
        className="w-6 h-6 inline-flex items-center justify-center rounded-md disabled:opacity-40"
        style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
        <Plus className="w-3 h-3" />
      </button>
    </span>
  );
}

function DayCell({ cell, days, index, board, disabled, onOpen, onStep }) {
  if (cell.off) {
    return (
      <div className="rounded-xl p-2 min-h-[96px] text-[11.5px] font-semibold" style={{ background: HATCH, border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
        {cell.off}
      </div>
    );
  }
  if (!cell.lesson_id && !cell.title) {
    return (
      <div className="rounded-xl p-2 min-h-[96px] text-[11.5px] italic" style={{ border: '1px dashed var(--border)', color: 'var(--text-light)' }}>
        Nothing planned
      </div>
    );
  }
  const lesson = (board.lessons || []).find(l => l.lesson_id === cell.lesson_id);
  const colour = cell.lesson_id ? lessonColour(cell.lesson_id) : '#8A6A4F';
  const named = !cell.lesson_id || startsRow(days, index);
  const last = cell.lesson_id && endsLesson(board, cell.date, cell.lesson_id);
  return (
    <div role="button" tabIndex={0} onClick={() => lesson && onOpen(lesson.lesson_id)}
      onKeyDown={event => { if (lesson && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); onOpen(lesson.lesson_id); } }}
      className="ahead-cell rounded-xl p-2 min-h-[96px] flex flex-col gap-1 text-left min-w-0"
      style={{ background: 'white', border: '1px solid var(--border)', borderTop: `4px solid ${colour}`, cursor: lesson ? 'pointer' : 'default' }}>
      {named && cell.kind === 'assessment' && (
        <span className="text-[10.5px] font-bold" style={{ color: 'var(--text-mid)' }}>Test day</span>
      )}
      {named && (
        <span className="text-[12.5px] font-bold leading-snug line-clamp-3" style={{ color: 'var(--text-dark)' }}>
          {cell.title}
        </span>
      )}
      {cell.number && (cell.of > 1 || !named) && (
        <span className="text-[11px] font-bold" style={{ color: colour }}>{dayOf(cell)}</span>
      )}
      <span className="flex flex-wrap gap-1">
        {chipsFor(cell.materials).map(chip => <Chip key={chip.kind} {...chip} made={Boolean(cell.made)} />)}
      </span>
      {last && lesson?.can_change && (
        <span className="mt-auto pt-1">
          <Stepper total={lesson.total} disabled={disabled} label={lesson.title} onStep={step => onStep(lesson.lesson_id, step)} />
        </span>
      )}
    </div>
  );
}

function LessonDrawer({ lesson, disabled, onStep, onClose, onOpenWeek }) {
  const panel = useRef(null);
  useEffect(() => {
    panel.current?.focus();
    const close = event => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);
  const first = lesson.days[0]?.date;
  const last = lesson.days[lesson.days.length - 1]?.date;
  const builtDay = lesson.days.find(day => day.built);
  // On the page's own layer the Lulia panel would cover it, so it opens on the document's.
  return createPortal(
    <div className="fixed inset-0 z-[110] flex justify-end" style={{ background: 'rgba(40, 30, 20, 0.25)' }} onClick={onClose}>
      <aside ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label={lesson.title}
        className="h-full w-full max-w-[460px] overflow-y-auto p-6 space-y-4 outline-none"
        style={{ background: 'var(--warm-bg, #F5EDE0)', boxShadow: '-8px 0 30px var(--shadow, rgba(0,0,0,.12))' }}
        onClick={event => event.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[11px] font-extrabold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>
              {[lesson.unit, ...(lesson.standards || []).slice(0, 2)].filter(Boolean).join(' · ')}
            </p>
            <h3 className="font-serif text-[22px] leading-tight mt-1" style={{ color: 'var(--text-dark)' }}>{lesson.title}</h3>
            <p className="text-[12.5px] mt-1" style={{ color: 'var(--text-mid)' }}>
              {first && last && (first === last ? longDay(first) : `${longDay(first)} – ${longDay(last)}`)}
              {lesson.continues ? ', and on past this plan' : ''}
            </p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1 rounded-md" style={{ color: 'var(--text-mid)' }}>
            <X className="w-5 h-5" />
          </button>
        </div>

        {lesson.can_change ? (
          <div className="flex items-center gap-3">
            <Stepper total={lesson.total} disabled={disabled} label={lesson.title} onStep={step => onStep(lesson.lesson_id, step)} />
            <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
              A change moves the lessons after it, a school day at a time.
              {lesson.change ? ` ${Math.abs(lesson.change)} day${Math.abs(lesson.change) === 1 ? '' : 's'} ${lesson.change > 0 ? 'more' : 'fewer'} than your calendar.` : ''}
            </p>
          </div>
        ) : (
          <p className="text-[12.5px] rounded-xl px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
            {daysText(lesson.total)}. {lesson.why_not}
          </p>
        )}

        {lesson.objective && <p className="text-[13px]" style={{ color: 'var(--text-dark)' }}>{lesson.objective}</p>}

        <ol className="space-y-2">
          {lesson.days.map(day => (
            <li key={day.date} className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
              <p className="text-[12.5px] font-bold" style={{ color: 'var(--text-dark)' }}>
                <span style={{ color: 'var(--coral)' }}>Day {day.number}</span> · {longDay(day.date)}
                {day.heading ? ` · ${day.heading}` : ''}
              </p>
              {day.objective && <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>{day.objective}</p>}
              <div className="flex flex-wrap gap-1.5 mt-2">
                {chipsFor(day.materials).map(chip => (
                  <span key={chip.kind} className="inline-flex items-center gap-1 text-[11.5px] rounded-full pl-0.5 pr-2 py-0.5"
                    style={{ background: 'var(--cream)', color: 'var(--text-dark)' }}>
                    <Chip {...chip} made={Boolean(day.built)} /> {chip.label}
                  </span>
                ))}
              </div>
            </li>
          ))}
        </ol>

        <p className="text-[12px] rounded-xl px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
          One worksheet for the lesson, on its first day. A warm-up, a teacher guide and an exit ticket each day; a quiz on a
          test day. {builtDay
            ? 'Some of these days are built already: change them in the check-in for their week, or start that week over.'
            : 'Each day’s sheets are made with its week, after the check-in for the week before.'}
        </p>
        {first && (
          <button type="button" onClick={() => { onClose(); onOpenWeek(first); }}
            className="action-secondary px-4 py-2 rounded-xl text-[13px] font-bold">
            Open its first week
          </button>
        )}
      </aside>
    </div>,
    document.body,
  );
}

export default function PlanAhead({ classId, weekDate, disabled = false, refreshKey = 0, onOpenWeek, onPlanChanged }) {
  const [board, setBoard] = useState(null);
  const [working, setWorking] = useState('');
  const [said, setSaid] = useState(null);
  const [error, setError] = useState('');
  const [failed, setFailed] = useState(false);       // the board could not be read: not the same as no plan
  const [openLesson, setOpenLesson] = useState(null);
  const open = useRef(true);
  const waiting = useRef(false);

  useEffect(() => { open.current = true; return () => { open.current = false; }; }, []);

  async function load(signal) {
    const params = new URLSearchParams({ class_id: classId, week_start: weekDate });
    try {
      const data = await apiFetch(`/api/v1/next-week/ahead?${params}`, signal ? { signal } : {});
      if (!open.current || signal?.aborted) return;
      setBoard(data);
      setFailed(false);
      const now = isWaiting(data);
      if (waiting.current && !now) onPlanChanged?.('built');
      waiting.current = now;
    } catch {
      if (open.current && !signal?.aborted) setFailed(true);
    }
  }

  // Another class or week: its own board, never the last one's.
  useEffect(() => { setBoard(null); setFailed(false); }, [classId, weekDate]);

  useEffect(() => {
    if (!classId) return undefined;
    const request = new AbortController();
    setSaid(null);
    setError('');
    load(request.signal);
    return () => request.abort();
  }, [classId, weekDate, refreshKey]);

  // While the job runner makes a week, look again now and then.
  useEffect(() => {
    if (!board || !isWaiting(board)) return undefined;
    const timer = setTimeout(() => load(), 8000);
    return () => clearTimeout(timer);
  }, [board]);

  async function act(name, fn) {
    setWorking(name);
    setError('');
    try {
      await fn();
    } catch (e) {
      if (open.current) setError(plainError(e));
    } finally {
      if (open.current) setWorking('');
    }
  }

  function saveSettings(weeks, auto) {
    return act('settings', async () => {
      const data = await apiFetch('/api/v1/next-week/plan-ahead', {
        method: 'PUT', body: JSON.stringify({ class_id: classId, week_start: weekDate, weeks, auto }),
      });
      if (!open.current) return;
      setBoard(data);
      setSaid(auto && !board?.settings?.auto
        ? { text: `Approved. Each week's plan and sheets are made after you say how the week before went, through ${longDay(data.settings.through)}.` }
        : null);
    });
  }

  function step(lessonId, change, undo = false) {
    return act('length', async () => {
      const data = await apiFetch('/api/v1/next-week/lesson-days', {
        method: 'PUT', body: JSON.stringify({ class_id: classId, lesson_id: lessonId, step: change, week_start: weekDate, weeks: board?.settings?.weeks || 1 }),
      });
      if (!open.current) return;
      setBoard(data);
      setSaid(undo ? null : { text: data.said, undo: { lessonId, change: -change } });
      onPlanChanged?.('lengths');
    });
  }

  function makeWeek(monday) {
    return act('build', async () => {
      await apiFetch('/api/v1/next-week/plan-ahead/build', { method: 'POST', body: JSON.stringify({ class_id: classId, week_start: monday }) });
      await load();
    });
  }

  const retry = (
    <button type="button" onClick={() => { setFailed(false); load(); }} className="font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
      Try again
    </button>
  );
  if (failed && !board) {
    return (
      <p role="alert" className="rounded-card px-5 py-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] font-semibold"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--red)' }}>
        Lulia couldn&apos;t load the weeks ahead. Everything you saved is still there. {retry}
      </p>
    );
  }
  if (!board?.has_plan || !board.weeks?.length) return null;
  const settings = board.settings || {};
  const weeks = settings.weeks || 1;
  const busy = disabled || Boolean(working);
  const approved = settings.auto && settings.through && settings.through >= board.through;
  const shownLesson = openLesson ? (board.lessons || []).find(l => l.lesson_id === openLesson) : null;
  const runsOver = (board.lessons || []).filter(l => l.continues && l.days[l.days.length - 1]?.date === board.through);

  return (
    <section aria-labelledby="plan-ahead-title" className="rounded-card p-5 space-y-4" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <style>{`.ahead-cell { transition: box-shadow .15s } .ahead-cell:hover { box-shadow: 0 2px 10px var(--shadow) }
        .ahead-cell:focus-visible { outline: 2px solid var(--coral); outline-offset: 2px }`}</style>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div>
          <h2 id="plan-ahead-title" className="text-[11px] font-extrabold uppercase tracking-wider mb-1.5" style={{ color: 'var(--text-mid)' }}>Plan ahead</h2>
          <div role="radiogroup" aria-label="How many weeks to plan" className="inline-flex rounded-xl overflow-hidden" style={{ border: '1px solid var(--border)' }}>
            {Array.from({ length: MAX_WEEKS }, (_, i) => i + 1).map(n => (
              <button key={n} type="button" role="radio" aria-checked={weeks === n} disabled={busy}
                onClick={() => n !== weeks && saveSettings(n, Boolean(settings.auto))}
                className="px-3.5 py-1.5 text-[13px] font-bold disabled:opacity-60"
                style={weeks === n ? { background: 'var(--coral)', color: 'white' } : { background: 'white', color: 'var(--text-dark)' }}>
                {n} week{n === 1 ? '' : 's'}
              </button>
            ))}
          </div>
        </div>
        <p className="flex-1 min-w-[240px] text-[13px]" style={{ color: 'var(--text-mid)' }}>
          {weeks > 1 ? (
            <>
              <b style={{ color: 'var(--text-dark)' }}>{summaryLine(board)}</b> {breaksLine(board)} Lessons take the days your
              calendar gives them; change any with − and +.
            </>
          ) : 'Plan 2 to 4 weeks to see each lesson across its days and change how many days it takes.'}
        </p>
        {weeks > 1 && (approved ? (
          <div className="text-[12.5px] text-right" style={{ color: 'var(--text-mid)' }}>
            <span className="inline-block rounded-full px-2.5 py-1 font-bold" style={TONES.good}>Plan approved</span>
            <button type="button" disabled={busy} onClick={() => saveSettings(weeks, false)}
              className="block ml-auto mt-1 underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--coral)' }}>
              Stop making weeks by themselves
            </button>
          </div>
        ) : (
          <button type="button" disabled={busy} onClick={() => saveSettings(weeks, true)}
            title="Each week's plan and sheets are made after you say how the week before went"
            className="action-primary inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold">
            {working === 'settings' && <Loader2 className="w-4 h-4 animate-spin" />} Approve the plan
          </button>
        ))}
      </div>

      {error && <p role="alert" className="text-[13px] rounded-xl px-3 py-2" style={{ background: '#FEF2F2', color: '#B91C1C' }}>{error}</p>}
      {failed && (
        <p role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] font-semibold" style={{ color: 'var(--red)' }}>
          Lulia couldn&apos;t check the weeks ahead again, so this may not be up to date. {retry}
        </p>
      )}
      {said?.text && (
        <p role="status" className="text-[13px] rounded-xl px-3 py-2" style={{ background: '#FDF3D7', color: 'var(--text-dark)' }}>
          {said.text}{' '}
          {said.undo && (
            <button type="button" disabled={busy} onClick={() => step(said.undo.lessonId, said.undo.change, true)}
              className="font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--coral)' }}>Undo</button>
          )}
        </p>
      )}

      {weeks > 1 && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Your next {board.weeks.length} weeks</h3>
            <div className="flex flex-wrap gap-1.5 text-[11.5px]" style={{ color: 'var(--text-dark)' }}>
              {board.materials.concat(board.materials.includes('quiz_test') ? ['exit_ticket'] : [])
                .filter((kind, i, all) => MATERIAL_CHIPS[kind] && all.indexOf(kind) === i).map(kind => (
                  <span key={kind} className="inline-flex items-center gap-1 rounded-full pl-0.5 pr-2 py-0.5" style={{ background: 'white', border: '1px solid var(--border)' }}>
                    <Chip kind={kind} {...MATERIAL_CHIPS[kind]} made /> {MATERIAL_CHIPS[kind].label}
                  </span>
                ))}
              <span className="inline-flex items-center gap-1 rounded-full pl-0.5 pr-2 py-0.5" style={{ background: 'white', border: '1px solid var(--border)' }}>
                <Chip kind="planned" letter="E" label="Planned" colour="#9C8B78" /> Planned, made with its week
              </span>
            </div>
          </div>

          {board.weeks.map((week, index) => {
            const state = weekState(week, settings, index);
            const gap = (board.breaks || []).find(b => b.after === index);
            return (
              <div key={week.monday}>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-2">
                  <h4 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>Week {index + 1}</h4>
                  <span className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{shortDay(week.monday)} – {shortDay(week.friday)}</span>
                  <span className="text-[11.5px] font-bold rounded-full px-2.5 py-0.5" style={TONES[state.tone]}>{state.text}</span>
                  {week.monday !== weekDate && (
                    <button type="button" disabled={disabled} onClick={() => onOpenWeek(week.monday)}
                      className="text-[12.5px] font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--coral)' }}>
                      Open this week
                    </button>
                  )}
                  {state.tone === 'bad' && !week.state && (
                    <button type="button" disabled={busy} onClick={() => makeWeek(week.monday)}
                      className="text-[12.5px] font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--coral)' }}>
                      Try again
                    </button>
                  )}
                </div>
                {state.message && <p className="text-[12.5px] mb-2" style={{ color: '#B23A2B' }}>{state.message}</p>}
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-1.5">
                  {week.days.map((cell, i) => (
                    <div key={cell.date} className="min-w-0">
                      <p className="text-[10.5px] font-extrabold uppercase tracking-wider mb-1" style={{ color: cell.past ? 'var(--text-light)' : 'var(--text-mid)' }}>
                        {shortDay(cell.date)}
                      </p>
                      <DayCell cell={cell} days={week.days} index={i} board={board} disabled={busy} onOpen={setOpenLesson}
                        onStep={(id, change) => step(id, change)} />
                    </div>
                  ))}
                </div>
                {gap && (
                  <div className="mt-3 rounded-xl px-4 py-2.5 text-[13px] font-semibold" style={{ background: HATCH, border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                    {gap.label} · {shortDay(gap.from)} – {shortDay(gap.to)} · no lessons planned, and the plan picks up where it left off.
                  </div>
                )}
              </div>
            );
          })}

          {runsOver.length > 0 && (
            <p className="text-[12.5px] rounded-xl px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
              {runsOver.map(l => l.title).join(' and ')} {runsOver.length === 1 ? 'goes' : 'go'} on past this plan.
              {weeks < MAX_WEEKS ? ' Plan one more week to see the rest, or leave it: the next plan starts where this one ends.' : ''}
            </p>
          )}
        </>
      )}

      {shownLesson && (
        <LessonDrawer lesson={shownLesson} disabled={busy} onStep={(id, change) => step(id, change)}
          onClose={() => setOpenLesson(null)} onOpenWeek={onOpenWeek} />
      )}
    </section>
  );
}

/** A class with no calendar (Phase 144): Lulia suggests the lessons for the unit and standards chosen, and their days.
 * Nothing is kept until the teacher saves them as the class's plan. */
export function LessonSuggestions({ classId, weekDate, unitId, codes, note, disabled = false, onSaved }) {
  const [weeks, setWeeks] = useState(2);
  const [suggestion, setSuggestion] = useState(null);
  const [working, setWorking] = useState('');
  const [error, setError] = useState('');
  const open = useRef(true);
  useEffect(() => { open.current = true; return () => { open.current = false; }; }, []);
  useEffect(() => { setSuggestion(null); setError(''); }, [classId, unitId]);

  async function suggest() {
    setWorking('suggest');
    setError('');
    try {
      const data = await apiFetch('/api/v1/next-week/lessons/suggest', {
        method: 'POST', body: JSON.stringify({ class_id: classId, unit_id: unitId, standards: codes, note: note || null, week_start: weekDate, weeks }),
      });
      if (open.current) setSuggestion({ ...data, asked: [...(codes || [])] });
    } catch (e) {
      if (open.current) setError(plainError(e));
    } finally {
      if (open.current) setWorking('');
    }
  }

  async function save() {
    setWorking('save');
    setError('');
    try {
      const lessons = suggestion.lessons.map(({ title, objective, days, standards, kind }) => ({ title, objective, days, standards, kind }));
      await apiFetch('/api/v1/next-week/plan-ahead', {
        method: 'PUT', body: JSON.stringify({ class_id: classId, week_start: weekDate, weeks, auto: false }),
      }).catch(() => null);
      const data = await apiFetch('/api/v1/next-week/lessons', {
        method: 'PUT', body: JSON.stringify({ class_id: classId, unit: suggestion.unit, lessons, week_start: weekDate, weeks }),
      });
      if (!open.current) return;
      setSuggestion(null);
      onSaved?.(data);
    } catch (e) {
      if (open.current) setError(plainError(e));
    } finally {
      if (open.current) setWorking('');
    }
  }

  const busy = disabled || Boolean(working);
  const update = lessons => setSuggestion(prev => ({ ...prev, lessons }));
  return (
    <section aria-labelledby="lesson-suggestions-title" className="mt-4 rounded-xl p-4 space-y-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="lesson-suggestions-title" className="font-serif text-[17px]" style={{ color: 'var(--text-dark)' }}>Plan more than a week</h3>
        {!suggestion && (
          <label className="text-[12.5px] font-bold" style={{ color: 'var(--text-mid)' }}>
            For{' '}
            <select value={weeks} disabled={busy} onChange={e => setWeeks(Number(e.target.value))}
              className="rounded-lg px-2 py-1 text-[13px]" style={{ border: '1px solid var(--border)', background: 'white' }}>
              {[1, 2, 3, 4].map(n => <option key={n} value={n}>{n} week{n === 1 ? '' : 's'}</option>)}
            </select>
          </label>
        )}
      </div>
      <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
        This class has no calendar of lessons. Lulia can suggest the lessons for the unit and standards you chose, and how
        many days each takes. Change any length, then save them as the class&apos;s plan.
      </p>
      {error && <p role="alert" className="text-[12.5px]" style={{ color: '#B91C1C' }}>{error}</p>}
      {!suggestion ? (
        <button type="button" disabled={busy || !unitId || !codes?.length} onClick={suggest}
          title={unitId && codes?.length ? undefined : 'Choose a unit and its standards first'}
          className="action-secondary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold">
          {working === 'suggest' && <Loader2 className="w-4 h-4 animate-spin" />}
          {working === 'suggest' ? 'Lulia is planning the lessons...' : 'Suggest lessons and their days'}
        </button>
      ) : (
        <>
          <ul className="divide-y" style={{ borderColor: 'var(--border)' }}>
            {suggestion.lessons.map((lesson, i) => (
              <li key={i} className="py-2 flex flex-wrap items-center gap-2">
                <input value={lesson.title} disabled={busy} aria-label={`Lesson ${i + 1}`} maxLength={160}
                  onChange={e => update(suggestion.lessons.map((l, j) => (j === i ? { ...l, title: e.target.value } : l)))}
                  className="flex-1 min-w-[180px] rounded-lg px-2 py-1 text-[13px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }} />
                <span className="text-[11.5px]" style={{ color: 'var(--text-mid)' }}>
                  {lesson.kind === 'assessment' ? 'Test day · ' : ''}{(lesson.standards || []).join(', ')}
                </span>
                <Stepper total={lesson.days} disabled={busy} label={lesson.title} onStep={change => update(stepDays(suggestion.lessons, i, change))} />
                <button type="button" disabled={busy || suggestion.lessons.length < 2} aria-label={`Remove ${lesson.title}`}
                  onClick={() => update(suggestion.lessons.filter((_, j) => j !== i))} className="p-1 disabled:opacity-40" style={{ color: 'var(--text-light)' }}>
                  <X className="w-4 h-4" />
                </button>
              </li>
            ))}
          </ul>
          <p className="text-[12.5px] rounded-lg px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
            {suggestionLine(suggestion.lessons, suggestion.school_days,
              suggestion.asked.filter(code => !suggestion.lessons.some(l => (l.standards || []).includes(code))))}
          </p>
          <div className="flex flex-wrap gap-3">
            <button type="button" disabled={busy || suggestion.lessons.some(l => !l.title.trim())} onClick={save}
              className="action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold">
              {working === 'save' && <Loader2 className="w-4 h-4 animate-spin" />} Save as this class&apos;s plan
            </button>
            <button type="button" disabled={busy} onClick={() => setSuggestion(null)} className="text-[13px] font-bold underline underline-offset-2" style={{ color: 'var(--text-mid)' }}>
              Discard
            </button>
          </div>
        </>
      )}
    </section>
  );
}
