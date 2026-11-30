'use client';
// Match calendar days to HMH lessons (Phase 115). A calendar that names a day in a few words ("Adding fractions · Unlike
// denominators") gives Lulia no module and lesson to go by, so Lulia suggests a lesson of the class's own book and the
// teacher accepts or changes it here. Until Use these is pressed, a suggestion puts nothing on any day.
import { useEffect, useState } from 'react';
import { Check, Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { blanks, byUnit, choicesToSave, datesLabel, hmhName, keepPicks, livePicks, readPicks, settled, toReview } from '@/lib/hmhMatch.mjs';

const MAX_HMH = 3;
const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function plain(error) {
  const text = String(error?.message || '').replace(/^API \d+: /, '');
  try { const body = JSON.parse(text); return body.error || body.detail || "Lulia couldn't save that."; } catch { return text || "Lulia couldn't save that."; }
}

function Row({ lesson, keys, hmh, groups, suggested, lookedFor, says, disabled, onChange }) {
  const known = new Map(hmh.map((h) => [h.key, h]));
  return (
    <li className="py-2.5" style={{ borderTop: '1px solid var(--border)' }}>
      <p className="text-[13.5px] font-bold" style={{ color: 'var(--text-dark)' }}>{lesson.title}</p>
      <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>{[datesLabel(lesson.dates, lesson.days), lesson.unit].filter(Boolean).join(' · ')}</p>
      {says && (
        <p className="text-[12px] mt-0.5" style={{ color: '#8A5A00' }}>
          Your calendar&apos;s number points to {hmhName(known.get(says))}, but the words name something else, so Lulia asks.
        </p>
      )}
      <div className="mt-1 flex flex-wrap items-center gap-1.5">
        {(keys || []).map((key) => (
          <span key={key} className="inline-flex items-center gap-1 rounded-lg pl-2 pr-1 py-0.5 text-[12.5px] font-bold"
            style={{ background: suggested ? '#FFF4D6' : '#E6F0EC', color: 'var(--text-dark)' }}>
            {hmhName(known.get(key)) || key}
            <button type="button" disabled={disabled} aria-label={`Take out ${known.get(key)?.title || key}`} onClick={() => onChange(keys.filter((k) => k !== key))}
              className="p-0.5 rounded disabled:opacity-50"><X className="w-3.5 h-3.5" aria-hidden /></button>
          </span>
        ))}
        {keys && !keys.length && <span className="text-[12.5px] italic" style={{ color: 'var(--text-light)' }}>No HMH lesson for this day</span>}
        {!keys && lookedFor && <span className="text-[12.5px] italic" style={{ color: 'var(--text-light)' }}>Lulia found none in your book.</span>}
        {(!keys || keys.length < MAX_HMH) && (
          <select value="" disabled={disabled} aria-label={`HMH lesson for ${lesson.title}`} className="rounded-lg px-2 py-1 text-[12.5px] max-w-[260px]"
            style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-mid)' }}
            onChange={(e) => {
              const value = e.target.value;
              if (value === '-') onChange([]);
              else if (value) onChange([...(keys || []).filter((k) => k !== value), value]);
            }}>
            <option value="">{keys?.length ? 'Add another…' : 'Choose an HMH lesson…'}</option>
            {!(keys && !keys.length) && <option value="-">None of HMH&apos;s lessons</option>}
            {groups.map((g) => (
              <optgroup key={g.name} label={g.name}>
                {g.lessons.filter((h) => !(keys || []).includes(h.key)).map((h) => (
                  <option key={h.key} value={h.key}>{[h.lesson_label, h.title].filter(Boolean).join(': ')}{h.book_pages ? ` (pp. ${h.book_pages})` : ''}</option>
                ))}
              </optgroup>
            ))}
          </select>
        )}
      </div>
    </li>
  );
}

/** `matches` is GET /textbook/classes/{id}/matches; `onMatches` gets it again after a change, `onUsed` after Use these. */
export default function HmhMatches({ classId, className, matches, onMatches, onUsed }) {
  const [picked, setChanged] = useState(() => (typeof window === 'undefined' ? {} : readPicks(window.sessionStorage, classId)));
  const [busy, setBusy] = useState('');
  const [note, setNote] = useState('');
  const [showSettled, setShowSettled] = useState(false);
  useEffect(() => { keepPicks(window.sessionStorage, classId, picked); }, [classId, picked]);
  if (!matches || !matches.hmh.length || !matches.lessons.length) return null;

  const changed = livePicks(matches, picked);
  const unsaved = Object.keys(changed).length;
  const review = toReview(matches);
  const done = settled(matches);
  const groups = byUnit(matches.hmh);
  const save = choicesToSave(matches, changed);
  const fromWords = review.filter((l) => l.source === null).length;
  const empty = blanks(matches, changed);

  async function suggest() {
    setBusy('suggest'); setNote('');
    try {
      const got = await apiFetch(`/api/v1/textbook/classes/${classId}/matches/suggest`, { method: 'POST' });
      onMatches(got);
      if (got.note) setNote(got.note);
      else if (!got.waiting) setNote('Lulia found no lesson of your book for these. Choose one below, or leave them.');
    } catch (e) { setNote(plain(e)); } finally { setBusy(''); }
  }
  async function put(choices, after) {
    setBusy('save'); setNote('');
    try {
      const got = await apiFetch(`/api/v1/textbook/classes/${classId}/matches`, { method: 'PUT', body: JSON.stringify({ choices }) });
      const saved = new Set(choices.map((c) => c.lesson_id));
      setChanged((now) => Object.fromEntries(Object.entries(now).filter(([id]) => !saved.has(id))));
      onMatches(got);
      after?.(got);
    } catch (e) { setNote(plain(e)); } finally { setBusy(''); }
  }

  return (
    <div className="rounded-2xl p-4" style={card} role="region" aria-label="Match your calendar to HMH">
      <h2 className="font-extrabold text-[15px]" style={{ color: 'var(--text-dark)' }}>Match your calendar to HMH</h2>
      {review.length > 0 ? (
        <>
          <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
            {review.length} of {className}&apos;s {matches.lessons.length} coming lessons {review.length === 1 ? 'has' : 'have'} no HMH lesson yet, because {review.length === 1 ? 'it names' : 'they name'} no lesson number.
            {' '}{matches.waiting > 0 ? 'Yellow is Lulia’s suggestion: change what is wrong, then press Use these.' : 'Lulia can suggest them; nothing is used until you say so.'}
          </p>
          {fromWords > 0 && (
            <button type="button" disabled={!!busy} onClick={suggest}
              className="mt-2 px-3.5 py-1.5 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5 disabled:opacity-60"
              style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-dark)' }}>
              {busy === 'suggest' && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />}
              {busy === 'suggest' ? 'Looking through your book…' : 'Suggest HMH lessons'}
            </button>
          )}
          <ul className="mt-2">
            {review.map((l) => (
              <Row key={l.lesson_id} lesson={l} hmh={matches.hmh} groups={groups} disabled={!!busy} says={l.calendar_says}
                keys={changed[l.lesson_id] ?? (l.source === 'suggested' && l.keys.length ? l.keys : null)} lookedFor={l.source === 'suggested'}
                suggested={l.source === 'suggested' && changed[l.lesson_id] === undefined}
                onChange={(keys) => setChanged({ ...changed, [l.lesson_id]: keys })} />
            ))}
          </ul>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <button type="button" disabled={!!busy || !save.length} onClick={() => put(save, onUsed)}
              className="action-primary px-4 py-2 rounded-xl text-[14px] font-extrabold inline-flex items-center gap-2 disabled:opacity-60">
              {busy === 'save' && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />} Use these {save.length > 0 ? `(${save.length})` : ''}
            </button>
            {empty.length > 0 && (
              <button type="button" disabled={!!busy} className="text-[12.5px] font-bold underline underline-offset-2 disabled:opacity-60" style={{ color: 'var(--text-mid)' }}
                onClick={() => setChanged({ ...changed, ...Object.fromEntries(empty.map((l) => [l.lesson_id, []])) })}>
                HMH has none for the other {empty.length}
              </button>
            )}
            {unsaved > 0
              ? <span role="status" className="text-[12px] font-bold" style={{ color: '#8A5A00' }}>{unsaved} {unsaved === 1 ? 'choice is' : 'choices are'} not saved yet. Press Use these.</span>
              : <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>Their book pages, I Can and standards then show on those days.</span>}
          </div>
        </>
      ) : (
        <p className="text-[13px] mt-0.5 inline-flex items-center gap-1.5" style={{ color: 'var(--text-mid)' }}>
          <Check className="w-4 h-4" style={{ color: 'var(--sage)' }} aria-hidden /> Every coming lesson of {className} has its answer.
        </p>
      )}
      {note && <p role="status" className="text-[13px] mt-2" style={{ color: '#8A2416' }}>{note}</p>}
      {done.length > 0 && (
        <div className="mt-2">
          <button type="button" onClick={() => setShowSettled(!showSettled)} aria-expanded={showSettled}
            className="text-[12.5px] font-bold underline underline-offset-2" style={{ color: 'var(--text-mid)' }}>
            {showSettled ? 'Hide' : 'Show or change'} the {done.length} matched
          </button>
          {showSettled && (
            <ul className="mt-1">
              {done.map((l) => (
                <Row key={l.lesson_id} lesson={l} hmh={matches.hmh} groups={groups} disabled={!!busy} keys={l.keys}
                  onChange={(keys) => put([{ lesson_id: l.lesson_id, keys }])} />
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
