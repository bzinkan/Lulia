'use client';
import { useState } from 'react';
import Link from 'next/link';
import { X, Trash2, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useChangedSince, useCloseGuard } from '@/components/CloseGuard';
import { hasEntries } from '@/lib/closeGuard.mjs';
import PacingLessonReference from '@/components/PacingLessonReference';
import BoardView from '@/components/BoardView';
import { dayStory, storyHeading } from '@/lib/weekStory.mjs';
import MakeForLesson from '@/components/next-week/MakeForLesson';
import { changeHref } from '@/lib/lessonChange.mjs';
import { DAY_TYPES, ITEM_KINDS, OWN_DAY, OWN_DEFAULT_LABEL, apiError, fromIso, iso, longDate } from './calendarShared';

function Shell({ title, subtitle, onClose, children, footer }) {
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div
        className="rounded-card w-full max-w-md mx-4 max-h-[90vh] overflow-hidden flex flex-col"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={e => e.stopPropagation()}
        role="dialog" aria-modal="true" aria-label={title}
      >
        <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>{title}</h3>
            {subtitle && <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-light)' }}>{subtitle}</p>}
          </div>
          <button onClick={onClose} aria-label="Close"
            style={{ color: 'var(--text-light)', background: 'none', border: 'none', cursor: 'pointer' }}>
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 pb-4">{children}</div>
        {footer && (
          <div className="px-5 py-4 flex items-center gap-2" style={{ borderTop: '1px solid var(--border)' }}>
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const inputClass = 'w-full px-3 py-2 rounded-xl text-[13px] outline-none';

function ErrorLine({ error }) {
  if (!error) return null;
  return (
    <div className="mt-2 p-2.5 rounded-lg text-[12px]"
      style={{ background: 'rgba(239,68,68,0.08)', border: '1px solid #EF4444', color: '#B91C1C' }}>
      {error}
    </div>
  );
}

function CancelSave({ onClose, onSave, saving, disabled }) {
  return (
    <>
      <button onClick={onClose}
        className="ml-auto px-4 py-2 rounded-xl text-[13px] font-semibold"
        style={{ color: 'var(--text-mid)', border: '1px solid var(--border)', background: 'var(--warm-card)', cursor: 'pointer' }}>
        Cancel
      </button>
      <button onClick={onSave} disabled={saving || disabled}
        className="action-primary px-4 py-2 rounded-xl text-[13px] font-semibold flex items-center gap-2"
        style={{ border: 'none', cursor: 'pointer' }}>
        {saving && <Loader2 className="w-4 h-4 animate-spin" />} Save
      </button>
    </>
  );
}

/** Add one of the teacher's own items to a day, or edit / delete one. */
export function ItemModal({ date, item, onDone, onClose }) {
  const [kind, setKind] = useState(item?.kind || 'note');
  const [title, setTitle] = useState(item?.title || '');
  const [details, setDetails] = useState(item?.details || '');
  const [start, setStart] = useState(item?.start_time || '');
  const [end, setEnd] = useState(item?.end_time || '');
  const [day, setDay] = useState(item?.date || date);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const changed = useChangedSince({ kind, title, details, start, end, day });
  const unsaved = item ? changed : hasEntries({ title, details, start, end });
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: item ? 'your change' : 'this item' });

  async function run(fn) {
    setSaving(true); setError(null);
    try { await fn(); onDone(); onClose(); }
    catch (e) { setError(apiError(e)); }
    finally { setSaving(false); }
  }
  const save = () => run(() => apiFetch(
    item ? `/api/v1/teacher-calendar/items/${item.item_id}` : '/api/v1/teacher-calendar/items',
    { method: item ? 'PUT' : 'POST',
      body: JSON.stringify({ date: day, kind, title, details: details || null, start_time: start || null, end_time: end || null }) },
  ));
  const remove = () => run(() => apiFetch(`/api/v1/teacher-calendar/items/${item.item_id}`, { method: 'DELETE' }));

  return (
    <Shell
      title={item ? 'Edit' : `Add to ${longDate(date)}`}
      subtitle={item ? longDate(day) : 'Only you see this. It shows on the calendar for every class.'}
      onClose={requestClose}
      footer={<>
        {item && (
          <button onClick={remove} disabled={saving}
            className="px-3 py-2 rounded-xl text-[13px] font-semibold flex items-center gap-1.5 disabled:opacity-50"
            style={{ color: '#B91C1C', border: '1px solid var(--border)', background: 'var(--warm-card)', cursor: 'pointer' }}>
            <Trash2 className="w-4 h-4" /> Delete
          </button>
        )}
        <CancelSave onClose={requestClose} onSave={save} saving={saving} disabled={!title.trim()} />
      </>}
    >
      {guard}
      <div className="grid grid-cols-4 gap-1.5 mb-3">
        {ITEM_KINDS.map(k => {
          const on = kind === k.id;
          return (
            <button key={k.id} onClick={() => setKind(k.id)} aria-pressed={on}
              className="py-2 rounded-xl text-[12px] font-bold"
              style={{
                border: `1px solid ${on ? k.color : 'var(--border)'}`,
                background: on ? `${k.color}22` : 'transparent',
                color: on ? 'var(--text-dark)' : 'var(--text-mid)', cursor: 'pointer',
              }}>
              {k.label}
            </button>
          );
        })}
      </div>
      <input autoFocus value={title} onChange={e => setTitle(e.target.value.slice(0, 300))}
        onKeyDown={e => { if (e.key === 'Enter' && title.trim()) save(); }}
        placeholder={kind === 'note' ? 'Write a note…' : kind === 'reminder' ? 'What to remember' : 'What is it?'}
        aria-label="Title" className={`${inputClass} mb-2`} style={inputStyle} />
      <div className="grid grid-cols-2 gap-2 mb-2">
        <label className="text-[11px] font-semibold" style={{ color: 'var(--text-light)' }}>
          Starts (optional)
          <input type="time" value={start} onChange={e => setStart(e.target.value)} className={`${inputClass} mt-1`} style={inputStyle} />
        </label>
        <label className="text-[11px] font-semibold" style={{ color: 'var(--text-light)' }}>
          Ends (optional)
          <input type="time" value={end} onChange={e => setEnd(e.target.value)} className={`${inputClass} mt-1`} style={inputStyle} />
        </label>
      </div>
      <textarea value={details} onChange={e => setDetails(e.target.value.slice(0, 2000))} rows={2}
        placeholder="Details (optional)" aria-label="Details" className={`${inputClass} resize-none`} style={inputStyle} />
      {item && (
        <label className="block text-[11px] font-semibold mt-2" style={{ color: 'var(--text-light)' }}>
          Day
          <input type="date" value={day} onChange={e => e.target.value && setDay(e.target.value)}
            className={`${inputClass} mt-1`} style={inputStyle} />
        </label>
      )}
      <ErrorLine error={error} />
    </Shell>
  );
}

/** Weekdays from `from` to `to`, both included; 0 when the range is backwards. */
export function weekdaysBetween(from, to) {
  if (!from || !to || to < from) return 0;
  let n = 0;
  for (let d = new Date(`${from}T12:00:00`), end = new Date(`${to}T12:00:00`); d <= end; d.setDate(d.getDate() + 1)) {
    if (d.getDay() !== 0 && d.getDay() !== 6) n += 1;
    if (n > 400) break;
  }
  return n;
}

/** The weekdays from `from` to `to`, both included, as YYYY-MM-DD. */
export function weekdaysList(from, to) {
  const out = [];
  if (!from || !to || to < from) return out;
  for (let d = new Date(`${from}T12:00:00`), end = new Date(`${to}T12:00:00`); d <= end && out.length < 400; d.setDate(d.getDate() + 1)) {
    if (d.getDay() !== 0 && d.getDay() !== 6) out.push(iso(d));
  }
  return out;
}

/** Mark a day, or every weekday through a later date (a break): no school,
 *  half day, holiday, PD and so on, or back to a school day. Opened from a
 *  day, or from "Mark days off" with the dates to choose. With a class open, a day
 *  can also be kept for the teacher's own plans in that class only (Phase 169). */
export function DayTypeModal({ date, school, onDone, onClose, pickDates = false, classId = null, className = '', ownDay = null }) {
  const [from, setFrom] = useState(date);
  const [through, setThrough] = useState(date);
  // A day already marked opens on its own type; an ordinary school day opens on No school, the usual reason to come here.
  const [dayType, setDayType] = useState(ownDay && !(school && !school.is_school_day) ? OWN_DAY.id
    : school?.day_type && school.day_type !== 'school_day' ? school.day_type : 'no_school');
  const [label, setLabel] = useState(ownDay ? (ownDay.label === OWN_DEFAULT_LABEL ? '' : ownDay.label || '') : school?.label || '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const unsaved = useChangedSince({ from, through, dayType, label });
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: pickDates ? 'these days off' : 'your change to this day' });
  const count = weekdaysBetween(from, through);
  const types = classId ? [...DAY_TYPES, OWN_DAY] : DAY_TYPES;
  const own = dayType === OWN_DAY.id;

  async function save() {
    if (!count) { setError(through < from ? 'The last day comes before the first day.' : 'Those dates are a weekend.'); return; }
    setSaving(true); setError(null);
    const dates = weekdaysList(from, through);
    const today = iso(new Date());
    try {
      if (own) {
        await apiFetch('/api/v1/own-days', {
          method: 'PUT', body: JSON.stringify({ class_id: classId, dates, label: label.trim(), today }),
        });
      } else {
        if (ownDay && classId) {
          // The day was the teacher's own in this class: it goes back to Lulia's plan first.
          await apiFetch('/api/v1/own-days', {
            method: 'PUT', body: JSON.stringify({ class_id: classId, dates, own: false, today }),
          });
        }
        await apiFetch('/api/v1/manager/school-calendar/range', {
          method: 'POST',
          body: JSON.stringify({ start: from, end: through, day_type: dayType,
            label: dayType === 'school_day' ? null : (label.trim() || null) }),
        });
      }
      onDone(); onClose();
    } catch (e) { setError(apiError(e)); }
    finally { setSaving(false); }
  }

  const dateInput = (value, onChange, labelText) => (
    <label className="block text-[11px] font-semibold flex-1" style={{ color: 'var(--text-light)' }}>
      {labelText}
      <input type="date" value={value} onChange={e => e.target.value && onChange(e.target.value)}
        className={`${inputClass} mt-1`} style={inputStyle} />
    </label>
  );

  return (
    <Shell title={pickDates ? 'Mark days off' : longDate(date)}
      subtitle={pickDates ? 'A break, a holiday, a PD day: Next Week plans no lessons on days off.' : 'What kind of day is it?'}
      onClose={requestClose}
      footer={<CancelSave onClose={requestClose} onSave={save} saving={saving} />}>
      {guard}
      {pickDates && (
        <div className="flex gap-2 mb-3">
          {dateInput(from, v => { setFrom(v); if (through < v) setThrough(v); }, 'From')}
          {dateInput(through, setThrough, 'Through')}
        </div>
      )}
      <div className="grid grid-cols-2 gap-2">
        {types.map(t => {
          const on = dayType === t.id;
          return (
            <button key={t.id} onClick={() => setDayType(t.id)} aria-pressed={on}
              className="flex items-center gap-2 p-2 rounded-xl text-left"
              style={{ background: on ? `${t.color}1F` : 'transparent', border: `1px solid ${on ? t.color : 'var(--border)'}`, cursor: 'pointer' }}>
              <span className="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: t.color }} />
              <span className="text-[12px] font-semibold" style={{ color: 'var(--text-dark)' }}>{t.label}</span>
            </button>
          );
        })}
      </div>
      {own && (
        <p className="text-[12px] mt-3" style={{ color: 'var(--text-mid)' }}>
          Lulia plans no lesson or sheet on {count > 1 ? 'these days' : 'this day'} for {className || 'this class'} only,
          and its lessons move to the next school days. Your other classes keep theirs.
        </p>
      )}
      {dayType !== 'school_day' && (
        <input value={label} onChange={e => setLabel(e.target.value.slice(0, own ? 60 : 120))}
          placeholder={own ? 'What is it? (optional), for example Class project' : 'Label (optional), for example Winter break'}
          aria-label="Label" className={`${inputClass} mt-3`} style={inputStyle} />
      )}
      {!pickDates && <div className="flex mt-3">{dateInput(through, setThrough, 'Through (for a break of several days)')}</div>}
      {count > 1 && (
        <p className="text-[12px] mt-2" style={{ color: 'var(--text-mid)' }}>
          Marks {count} weekdays. Weekends stay as they are.
        </p>
      )}
      <ErrorLine error={error} />
    </Shell>
  );
}

/** The whole lesson for a day, as the approved plan wrote it. */
export function LessonModal({ date, lesson, onClose, className, guideId = null, classId = null }) {
  const total = lesson.procedures.reduce((n, p) => n + (p.duration_minutes || 0), 0);
  const [board, setBoard] = useState(false);
  if (board) {
    return <BoardView day={{ title: lesson.title, date, learning_objectives: lesson.learning_objectives,
      procedures: lesson.procedures, story: lesson.story }} className={className} guideId={guideId} onClose={() => setBoard(false)} />;
  }
  return (
    <Shell title={lesson.title} subtitle={`${longDate(date)}${total ? ` · ${total} minutes` : ''}`} onClose={onClose}>
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2 rounded-xl px-3 py-2"
        style={{ background: 'white', border: '1px solid var(--border)' }}>
        <div className="min-w-0">
          {dayStory(lesson) && (
            <div className="mb-2">
              <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--sage, #6BA08A)' }}>{storyHeading(dayStory(lesson))}</p>
              <p className="text-[13px] font-semibold" style={{ color: 'var(--text-dark)' }}>{dayStory(lesson).question}</p>
            </div>
          )}
          <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--teal, #4E8C96)' }}>Learning objectives</p>
          {(lesson.learning_objectives || []).length ? (
            lesson.learning_objectives.map(text => (
              <p key={text} className="text-[13px] font-semibold" style={{ color: 'var(--text-dark)' }}>{text}</p>
            ))
          ) : <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>None in this plan.</p>}
        </div>
        <button type="button" onClick={() => setBoard(true)} className="action-primary rounded-xl px-3 py-1.5 text-[12px] font-bold">
          Show on the board
        </button>
      </div>
      {lesson.pacing_lesson && (
        <div className="mb-3 rounded-xl px-3 py-2" style={{ background: 'var(--cream)' }}>
          <PacingLessonReference lesson={lesson.pacing_lesson} />
        </div>
      )}
      {/* The lesson on screen is what gets made, on its own day (Phase 160). */}
      <MakeForLesson classId={classId} className="mb-3" dayName={fromIso(date).toLocaleDateString('en-US', { weekday: 'long' })}
        target={{ day: date, ...(lesson.plan_id ? { plan: lesson.plan_id } : {}) }} />
      {/* A built week changes a day at a time, on Next Week, where its sheets are (Phase 197). */}
      {changeHref(date, lesson) && (
        <p className="text-[12px] mb-3" style={{ color: 'var(--text-mid)' }}>
          Need a different lesson this day?{' '}
          <Link href={changeHref(date, lesson)} className="font-bold" style={{ color: 'var(--coral)' }}>Change this day’s lesson ›</Link>
        </p>
      )}
      {lesson.objective && (
        <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>{lesson.objective}</p>
      )}
      {(lesson.practice || []).map((line, i) => (
        <p key={i} className="text-[13px] mb-2 rounded-xl px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-dark)' }}>
          <span className="font-bold">Practice on {line.site_name}:</span> {line.what}{line.ref ? ` (${line.ref})` : ''}
          {line.url && (
            <> · <a href={line.url} target="_blank" rel="noopener noreferrer" className="font-bold" style={{ color: 'var(--coral)' }}>Open {line.site_name}</a></>
          )}
        </p>
      ))}
      {lesson.procedures.length === 0 ? (
        <p className="text-[13px] italic" style={{ color: 'var(--text-light)' }}>The plan has no steps for this day.</p>
      ) : (
        <ol className="space-y-3">
          {lesson.procedures.map((p, i) => (
            <li key={i} className="pl-3" style={{ borderLeft: '3px solid var(--sage)' }}>
              <div className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
                {p.phase}
                {p.duration_minutes ? <span className="font-semibold" style={{ color: 'var(--text-light)' }}> · {p.duration_minutes} min</span> : null}
              </div>
              <p className="text-[13px] leading-snug mt-0.5" style={{ color: 'var(--text-mid)' }}>{p.description}</p>
            </li>
          ))}
        </ol>
      )}
      {lesson.standards.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-4">
          {lesson.standards.map(c => (
            <span key={c} className="text-[10px] font-bold px-1.5 py-0.5 rounded-md"
              style={{ background: 'rgba(107,160,138,0.14)', color: '#4D7D69' }}>{c}</span>
          ))}
        </div>
      )}
    </Shell>
  );
}
