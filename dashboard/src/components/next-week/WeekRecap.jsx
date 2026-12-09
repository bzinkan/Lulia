'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { iso, planningWeek } from '@/lib/schoolWeek.mjs';
import {
  MAX_MORE_DAYS, allAsPlanned, answersOf, dayList, moveText, outcomeChoices, recapSummary, recapTitle, resultText, unfinished,
} from '@/lib/weekRecap.mjs';

const MOVES_SHOWN = 7;

function plainError(error) {
  const match = String(error?.message || '').match(/^API \d+: ([\s\S]*)$/);
  try {
    const said = JSON.parse(match[1]).detail;
    if (typeof said === 'string') return said;
  } catch { /* not a plain answer */ }
  return "Lulia couldn't save that. Check your connection and try again.";
}

/** How the week before went, a lesson at a time (Phase 131). The later lessons move to match; nothing is built from it. */
export default function WeekRecap({ classId, weekDate, disabled = false, onSaved }) {
  const [recap, setRecap] = useState(null);
  const [lessons, setLessons] = useState([]);
  const [moveLater, setMoveLater] = useState(true);
  const [moves, setMoves] = useState([]);
  const [editing, setEditing] = useState(false);
  const [looking, setLooking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [making, setMaking] = useState(null);
  const open = useRef(false);
  const asked = useRef(0);
  const today = iso(new Date());

  function show(next) {
    setRecap(next);
    setLessons(next?.lessons || []);
    setMoveLater(next ? next.move_later : true);
    setMoves(next?.moves || []);
    setEditing(Boolean(next && !next.answered));
    setLooking(false);
    asked.current += 1;
  }

  useEffect(() => {
    open.current = true;
    show(null);
    setError('');
    if (!classId) return undefined;
    const request = new AbortController();
    const params = new URLSearchParams({ class_id: classId, week_start: weekDate, today });
    apiFetch(`/api/v1/next-week/recap?${params}`, { signal: request.signal })
      .then(data => { if (!request.signal.aborted) show(data?.recap || null); })
      .catch(() => { /* the week plans without it */ });
    return () => { open.current = false; request.abort(); };
  }, [classId, weekDate]);

  const body = (next, later, dryRun) => JSON.stringify({
    class_id: classId, week_start: recap.week_start, lessons: answersOf(next), move_later: later, dry_run: dryRun,
  });

  // What an answer would move, worked out by the server and shown before it is kept.
  async function look(next, later) {
    const turn = asked.current += 1;
    setLessons(next);
    setMoveLater(later);
    setError('');
    if (allAsPlanned(next)) {
      setMoves([]);
      setLooking(false);
      return;
    }
    setLooking(true);
    try {
      const data = await apiFetch('/api/v1/next-week/recap', { method: 'PUT', body: body(next, later, true) });
      if (open.current && turn === asked.current) setMoves(data.recap.moves || []);
    } catch (e) {
      if (open.current && turn === asked.current) setError(plainError(e));
    } finally {
      if (open.current && turn === asked.current) setLooking(false);
    }
  }

  function answer(id, change) {
    look(lessons.map(lesson => (lesson.lesson_id === id ? { ...lesson, ...change } : lesson)), moveLater);
  }

  async function save() {
    setSaving(true);
    setError('');
    const was = recap.answered ? JSON.stringify(recap.moves) : '[]';
    try {
      const data = await apiFetch('/api/v1/next-week/recap', { method: 'PUT', body: body(lessons, moveLater, false) });
      if (!open.current) return;
      show(data.recap);
      setMaking(data.making || null);
      onSaved?.(JSON.stringify(data.recap.moves) !== was, data.making || null);
    } catch (e) {
      if (open.current) setError(plainError(e));
    } finally {
      if (open.current) setSaving(false);
    }
  }

  if (!recap || !recap.lessons?.length) return null;

  const over = iso(planningWeek()) > recap.week_start;
  const title = recapTitle(recap.week_start, weekDate, today, over);
  const still = unfinished(lessons);
  const locked = disabled || saving;

  if (!editing) {
    return (
      <section aria-label={title} className="rounded-card px-5 py-4 flex flex-wrap items-center justify-between gap-3"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
          <b className="font-serif text-[16px] font-normal mr-2" style={{ color: 'var(--text-dark)' }}>{title}</b>
          {recapSummary(recap, over)}
          {making && (
            <span className="block mt-1 font-bold" style={{ color: 'var(--text-dark)' }}>
              Lulia is making the week of {new Date(`${making}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} now:
              its plan and sheets, from these answers.
            </span>
          )}
        </p>
        <button type="button" disabled={disabled} onClick={() => setEditing(true)}
          className="text-[13px] font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--coral)' }}>
          Change
        </button>
      </section>
    );
  }

  return (
    <section aria-labelledby="week-recap-title" className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <h2 id="week-recap-title" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>{title}</h2>
      <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
        {over ? 'Lulia starts the new week where your class really is.'
          : 'Answer what you know now. You can change it when the week is over.'}
      </p>

      <ul className="mt-4 space-y-2">
        {lessons.map(lesson => (
          <li key={lesson.lesson_id} className="rounded-xl px-3 py-2.5 grid gap-2 lg:grid-cols-[1fr_auto] lg:items-center"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
            <div className="min-w-0">
              <p className="text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>{lesson.title}</p>
              <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
                {dayList(lesson.days)}
                {!lesson.in_week && '. On your calendar, not in the week you built.'}
                {lesson.off.length > 0 && `. No school ${dayList(lesson.off)}.`}
                {lesson.later > 0 && `. ${lesson.later} more day${lesson.later === 1 ? '' : 's'} planned.`}
              </p>
              {lesson.results.length > 0 && (
                <p className="text-[12px] mt-0.5 flex flex-wrap gap-x-3">
                  {lesson.results.map(row => (
                    <span key={`${row.date}-${row.label}`}
                      style={{ color: row.average !== null && row.average < 70 ? 'var(--amber, #B45309)' : 'var(--teal, #4E8C96)' }}>
                      {resultText(row)}
                    </span>
                  ))}
                  {lesson.results.some(row => row.waiting > 0) && (
                    <Link href="/grades?view=review" className="font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>Approve them</Link>
                  )}
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-1.5" role="radiogroup" aria-label={`How ${lesson.title} went`}>
              {outcomeChoices(lesson, over ? null : today).map(choice => {
                const chosen = lesson.outcome === choice.id;
                return (
                  <button key={choice.id} type="button" role="radio" aria-checked={chosen} disabled={locked}
                    onClick={() => answer(lesson.lesson_id, { outcome: choice.id })}
                    className="rounded-full px-3 py-1.5 text-[12px] font-bold disabled:opacity-50"
                    style={{
                      background: chosen ? (choice.id === 'done' ? 'rgba(107,160,138,0.16)' : 'rgba(216,108,82,0.12)') : 'white',
                      color: chosen ? (choice.id === 'done' ? '#3F6E5B' : 'var(--coral)') : 'var(--text-mid)',
                      border: `1px solid ${chosen ? (choice.id === 'done' ? 'var(--sage)' : 'var(--coral)') : 'var(--border)'}`,
                    }}>
                    {choice.label}
                  </button>
                );
              })}
              {lesson.outcome === 'more' && (
                <select value={lesson.more_days || 1} disabled={locked} aria-label={`More days for ${lesson.title}`}
                  onChange={e => answer(lesson.lesson_id, { more_days: Number(e.target.value) })}
                  className="rounded-lg px-2 py-1.5 text-[12px]" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
                  {Array.from({ length: MAX_MORE_DAYS }, (_, i) => i + 1).map(n => (
                    <option key={n} value={n}>{n} more day{n === 1 ? '' : 's'}</option>
                  ))}
                </select>
              )}
            </div>
          </li>
        ))}
      </ul>

      {still.length > 0 && (
        <fieldset className="mt-4" disabled={locked}>
          <legend className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>The lessons after it</legend>
          <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-[13px]" style={{ color: 'var(--text-dark)' }}>
            <label className="inline-flex items-center gap-2">
              <input type="radio" name="week-recap-move" checked={moveLater} onChange={() => look(lessons, true)} style={{ accentColor: 'var(--coral)' }} />
              Move them back
            </label>
            <label className="inline-flex items-center gap-2">
              <input type="radio" name="week-recap-move" checked={!moveLater} onChange={() => look(lessons, false)} style={{ accentColor: 'var(--coral)' }} />
              Leave them on their dates. I&apos;ll fit it in.
            </label>
          </div>
        </fieldset>
      )}

      <div aria-live="polite">
        {moves.length > 0 && !allAsPlanned(lessons) && (
          <div className="mt-3 rounded-xl px-3 py-2.5 text-[12.5px]" style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
            <p className="font-bold flex items-center gap-2" style={{ color: 'var(--text-dark)' }}>
              The new dates {looking && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-label="Working out the dates" />}
            </p>
            <ul className="mt-1 grid sm:grid-cols-2 gap-x-6 gap-y-0.5">
              {moves.slice(0, MOVES_SHOWN).map(move => <li key={move.lesson_id}>{moveText(move)}</li>)}
              {moves.length > MOVES_SHOWN && <li>and {moves.length - MOVES_SHOWN} more</li>}
            </ul>
            <p className="mt-1.5 text-[11.5px]" style={{ color: 'var(--text-light)' }}>
              Only Lulia&apos;s dates move. Your Google calendar stays as it is. Days off are skipped, and an empty day takes up the move.
            </p>
          </div>
        )}
        {!recap.dated && still.length > 0 && moveLater && (
          <p className="mt-3 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>The next week you plan starts with it.</p>
        )}
      </div>

      {error && <p role="alert" className="mt-3 text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button type="button" onClick={save} disabled={locked}
          className="action-primary inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold disabled:opacity-50">
          {saving && <Loader2 className="w-4 h-4 animate-spin" />}
          {saving ? 'Saving…' : allAsPlanned(lessons) ? (over ? 'Everything went as planned' : 'Everything is on track') : still.length && moveLater ? 'Save and move the lessons' : 'Save'}
        </button>
        {recap.answered && (
          <button type="button" disabled={locked} onClick={() => show(recap)} className="text-[13px] font-bold underline underline-offset-2 disabled:opacity-50"
            style={{ color: 'var(--text-mid)' }}>
            Cancel
          </button>
        )}
      </div>
    </section>
  );
}
