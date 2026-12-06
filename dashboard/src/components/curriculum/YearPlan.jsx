'use client';

// The rest of a class's year (Phase 164), from the mockup Brian approved (docs/mockups/year-plan.html): the units on
// school days to the last day of school, the review held to the finish date, spare days, and what to do when the year
// runs behind. Every date is the server's; this page only shows them and sends the teacher's changes.

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowDown, ArrowUp, Check, Loader2, Minus, Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { stateName } from '@/lib/usStates';
import {
  colourOf, daysOffSummary, daysText, fitLine, fixLabel, localToday, moveUnit, namesText, shortDate, spanText, stepUnit,
  stripWeeks, teachLabel, unitDayRange, unitStatus, waitingUnits, weekdayDate,
} from '@/lib/yearPlan.mjs';
import AlreadyTaught from './AlreadyTaught';
import TeachNow from './TeachNow';

const HATCH = 'repeating-linear-gradient(135deg, #E8DDD0 0 2px, #FBF3E8 2px 4px)';
const SPARE = 'repeating-linear-gradient(0deg, #B9D7C8 0 3px, #fff 3px 5px)';
const LATE = 'repeating-linear-gradient(135deg, #B24E39 0 2px, #F2C2B5 2px 4px)';
const TONES = {
  ok: { background: '#E3F0E9', border: '1px solid #BFDCCD' },
  ask: { background: 'var(--amber-bg, #FEF3C7)', border: '1px solid #F2D58A' },
  quiet: { background: 'var(--cream, #FBF3E8)', border: '1px solid var(--border)' },
};

function Stepper({ value, label, min = 1, max = 60, disabled, onStep, why }) {
  return (
    <span className="inline-flex items-center rounded-[10px] overflow-hidden" title={why || undefined}
      style={{ border: '1px solid #C5B29D', background: 'white' }}>
      <button type="button" disabled={disabled || value <= min} onClick={() => onStep(-1)} aria-label={`One day fewer for ${label}`}
        className="w-7 h-7 inline-flex items-center justify-center disabled:opacity-35" style={{ color: 'var(--coral)' }}>
        <Minus className="w-3.5 h-3.5" />
      </button>
      <span className="min-w-[58px] text-center text-[12.5px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{daysText(value)}</span>
      <button type="button" disabled={disabled || value >= max} onClick={() => onStep(1)} aria-label={`One day more for ${label}`}
        className="w-7 h-7 inline-flex items-center justify-center disabled:opacity-35" style={{ color: 'var(--coral)' }}>
        <Plus className="w-3.5 h-3.5" />
      </button>
    </span>
  );
}

function Codes({ codes, taught = false }) {
  return (
    <span className="inline-flex flex-wrap gap-1 align-middle ml-1.5">
      {(codes || []).map(code => (
        <span key={code} className="text-[11px] font-extrabold rounded-md px-1.5 py-px whitespace-nowrap"
          style={taught ? { background: '#E3F0E9', color: '#2F5E4C' } : { background: '#E0EEF0', color: '#275D63' }}>
          {taught ? `✓ ${code}` : code}
        </span>
      ))}
    </span>
  );
}

function Strip({ year, colours }) {
  const weeks = stripWeeks(year.cells);
  const finish = year.settings.finish;
  const units = Object.fromEntries(year.units.map(unit => [unit.id, unit.name]));
  const legend = [
    ...year.units.map(unit => [colours[unit.id], unit.name]),
    [SPARE, 'Spare'], ['var(--coral)', 'Review'], ['#D9CEBF', 'After the test'], [HATCH, 'No school'],
    ...(year.cells.some(cell => cell.kind === 'empty') ? [['#EFE6DA', 'Not planned']] : []),
  ];
  const fill = cell => {
    if (cell.kind === 'off') return HATCH;
    if (cell.kind === 'unit') return colours[cell.unit] || '#E8DDD0';
    if (cell.kind === 'spare') return SPARE;
    if (cell.kind === 'review') return 'var(--coral)';
    if (cell.kind === 'late') return LATE;
    if (cell.kind === 'built') return '#9A8678';
    if (cell.kind === 'empty') return '#EFE6DA';
    return '#D9CEBF';
  };
  const say = cell => {
    const what = cell.kind === 'unit' ? units[cell.unit] : {
      off: cell.label, spare: 'Spare day', review: 'Review for the test', late: 'Review, after your finish date',
      open: 'After the test', built: cell.label, empty: 'Nothing planned',
    }[cell.kind];
    return `${weekdayDate(cell.date)}: ${what || ''}`;
  };
  return (
    <div className="overflow-x-auto pb-1 pt-1" role="img"
      aria-label={`The school days from ${shortDate(year.monday)} to ${shortDate(year.settings.last_day)}, coloured by unit`}>
      <div className="flex gap-[4px] w-max">
        {weeks.map(week => (
          <div key={week.monday} className="flex flex-col gap-1">
            <span className="h-4 text-[11px] font-extrabold whitespace-nowrap" style={{ color: '#756A5F' }}>{week.month}</span>
            <div className="flex gap-px">
              {week.days.map(cell => (
                <span key={cell.date} title={say(cell)} className="relative block w-[5px] h-[34px] rounded-[1.5px]"
                  style={{
                    background: fill(cell), opacity: cell.past ? 0.45 : 1,
                    outline: cell.today ? '2px solid var(--text-dark)' : undefined, outlineOffset: 1,
                    boxShadow: cell.date === finish ? '3px 0 0 -1px var(--text-dark)' : undefined,
                  }} />
              ))}
            </div>
            <span className="h-4 text-[10.5px] font-extrabold whitespace-nowrap" style={{ color: 'var(--text-dark)' }}>
              {week.days.some(cell => cell.today) ? '▲ Today' : ''}
              {week.days.some(cell => cell.date === finish) ? <span style={{ color: 'var(--coral)' }}>▲ Finish {shortDate(finish)}</span> : ''}
            </span>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5 mt-2 text-[12px]" style={{ color: 'var(--text-mid)' }}>
        {legend.map(([background, name]) => (
          <span key={name} className="inline-flex items-center gap-1.5">
            <i className="inline-block w-3.5 h-2.5 rounded-sm" style={{ background }} />{name}
          </span>
        ))}
      </div>
    </div>
  );
}

function DatesForm({ settings, busy, onSave, onCancel, saveLabel = 'Save' }) {
  const [finish, setFinish] = useState(settings.finish || '');
  const [last, setLast] = useState(settings.last_day || '');
  const [review, setReview] = useState(settings.review_days ?? 5);
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <label className="rounded-xl p-3 bg-white" style={{ border: '1px solid var(--border)' }}>
        <span className="block text-[12.5px] font-extrabold mb-1" style={{ color: 'var(--text-dark)' }}>Finish the tested units by</span>
        <input type="date" value={finish} onChange={e => setFinish(e.target.value)} className="rounded-lg px-2 py-1 text-[13px]"
          style={{ border: '1px solid #C5B29D', background: 'var(--warm-card)' }} />
        <span className="block text-[12px] mt-1.5" style={{ color: 'var(--text-mid)' }}>
          The last school day before your state test window, or the end of the year if there is no test.
        </span>
      </label>
      <label className="rounded-xl p-3 bg-white" style={{ border: '1px solid var(--border)' }}>
        <span className="block text-[12.5px] font-extrabold mb-1" style={{ color: 'var(--text-dark)' }}>Last day of school</span>
        <input type="date" value={last} onChange={e => setLast(e.target.value)} className="rounded-lg px-2 py-1 text-[13px]"
          style={{ border: '1px solid #C5B29D', background: 'var(--warm-card)' }} />
        <span className="block text-[12px] mt-1.5" style={{ color: 'var(--text-mid)' }}>For the weeks after the test.</span>
      </label>
      <div className="rounded-xl p-3 bg-white" style={{ border: '1px solid var(--border)' }}>
        <span className="block text-[12.5px] font-extrabold mb-1" style={{ color: 'var(--text-dark)' }}>Review before the test</span>
        <Stepper value={review} label="the review" min={0} max={15} onStep={step => setReview(r => Math.max(0, Math.min(15, r + step)))} />
        {onSave && (
          <div className="flex flex-wrap gap-2 mt-3">
            <button type="button" disabled={busy || !finish || !last} onClick={() => onSave({ finish, last_day: last, review_days: review })}
              className="action-primary px-3 py-1.5 rounded-lg text-[12.5px] font-bold disabled:opacity-50">{saveLabel}</button>
            {onCancel && (
              <button type="button" disabled={busy} onClick={onCancel} className="action-secondary px-3 py-1.5 rounded-lg text-[12.5px] font-bold">
                Cancel
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function Setup({ year, classId, courseName, onCourseStandards, busy, onPlanned, run }) {
  const setup = year.setup || {};
  const sources = setup.sources || [];
  const [source, setSource] = useState(sources.find(s => s.id === 'curriculum') ? 'curriculum' : 'state');
  const [finish, setFinish] = useState(year.settings.finish || '');
  const [last, setLast] = useState(year.settings.last_day || '');
  const [review, setReview] = useState(year.settings.review_days ?? 5);
  const chosen = sources.find(s => s.id === source) || sources[0];
  const off = daysOffSummary(setup.days_off, last);
  const state = setup.state_code ? stateName(setup.state_code) : 'Your state';
  const topicLabel = courseName ? `${courseName} topics` : `${state}'s topics`;
  const noCourseStandards = courseName && !sources.find(item => item.id === 'state')?.all_units?.length;
  const own = year.kind === 'calendar' || year.kind === 'hmh';

  async function plan() {
    await run('plan', () => apiFetch('/api/v1/year-plan/plan', {
      method: 'POST', body: JSON.stringify({ class_id: classId, source: chosen.id, finish, last_day: last, review_days: review, today: localToday() }),
    }), onPlanned);
  }
  async function save() {
    await run('save', () => apiFetch('/api/v1/year-plan/settings', {
      method: 'PUT', body: JSON.stringify({ class_id: classId, finish, last_day: last, review_days: review, today: localToday() }),
    }), onPlanned);
  }

  const label = 'block text-[12.5px] font-extrabold mb-1';
  return (
    <section className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>{year.ended ? 'Plan the next school year' : 'Plan the rest of the year'}</h2>
      <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
        {own
          ? `This class follows its ${year.kind === 'hmh' ? 'HMH lessons' : 'own calendar'}. Give the two dates Lulia can't know, and Lulia shows that plan across the year, with how it fits before your test.`
          : 'Lulia plans the units you have left and puts them on your school days. Lessons are written one unit at a time, so they are still right when the year moves.'}
        {year.planned && !own && ' Units planned before that have no lessons yet are replaced. Units with lessons stay.'}
      </p>

      {!own && (
        <>
          <h3 className="text-[13.5px] font-extrabold mt-5 mb-2" style={{ color: 'var(--text-dark)' }}>What&apos;s left to teach</h3>
          {noCourseStandards && <p className="text-sm">
            Choose standards to plan from {courseName} topics.{' '}
            <button type="button" className="font-bold underline" onClick={onCourseStandards}>Open course standards</button>
          </p>}
          {chosen?.codes?.length ? (
            <p className="text-[13px] leading-7" style={{ color: 'var(--text-mid)' }}>
              {setup.taught?.length > 0 && <>Taught:<Codes codes={setup.taught} taught /> <br /></>}
              To plan:<Codes codes={chosen.codes} />
            </p>
          ) : chosen && !noCourseStandards ? (
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>There are no remaining standards to plan from these topics.</p>
          ) : !courseName && (
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              Lulia has no standards for this class&apos;s grade and subject yet. Add your own units on Curriculum first.
            </p>
          )}
          <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>From your taught marks. Mark more on the standards tabs.</p>

          {sources.length > 0 && (
            <>
              <h3 className="text-[13.5px] font-extrabold mt-5 mb-2" style={{ color: 'var(--text-dark)' }}>Units from</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3" role="radiogroup" aria-label="Units from">
                {sources.map(item => (
                  <button key={item.id} type="button" role="radio" aria-checked={source === item.id} onClick={() => setSource(item.id)}
                    className="text-left rounded-xl px-4 py-3 bg-white"
                    style={{ border: `2px solid ${source === item.id ? 'var(--coral)' : 'var(--border)'}` }}>
                    <b className="block text-[14px]" style={{ color: 'var(--text-dark)' }}>{item.id === 'state' ? topicLabel : 'My units'}</b>
                    <span className="block text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
                      {item.id === 'state'
                        ? `Lulia puts ${topicLabel} in order and may split a big one. ${item.units.length} ${item.units.length === 1 ? 'topic has' : 'topics have'} standards left.`
                        : `The units you made on Curriculum, in your order. ${item.units.length} ${item.units.length === 1 ? 'has' : 'have'} standards left.`}
                    </span>
                  </button>
                ))}
              </div>
            </>
          )}
        </>
      )}

      <h3 className="text-[13.5px] font-extrabold mt-5 mb-2" style={{ color: 'var(--text-dark)' }}>The dates Lulia can&apos;t know</h3>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <label className="rounded-xl p-3 bg-white" style={{ border: '1px solid var(--border)' }}>
          <span className={label} style={{ color: 'var(--text-dark)' }}>Finish the tested units by</span>
          <input type="date" value={finish} onChange={e => setFinish(e.target.value)} className="rounded-lg px-2 py-1 text-[13px]"
            style={{ border: '1px solid #C5B29D', background: 'var(--warm-card)' }} />
          <span className="block text-[12px] mt-1.5" style={{ color: 'var(--text-mid)' }}>
            The last school day before your state test window, or the last day of school if there is no test.
          </span>
        </label>
        <label className="rounded-xl p-3 bg-white" style={{ border: '1px solid var(--border)' }}>
          <span className={label} style={{ color: 'var(--text-dark)' }}>Last day of school</span>
          <input type="date" value={last} onChange={e => setLast(e.target.value)} className="rounded-lg px-2 py-1 text-[13px]"
            style={{ border: '1px solid #C5B29D', background: 'var(--warm-card)' }} />
          <span className="block text-[12px] mt-1.5" style={{ color: 'var(--text-mid)' }}>For the weeks after the test.</span>
        </label>
        <div className="rounded-xl p-3 bg-white" style={{ border: '1px solid var(--border)' }}>
          <span className={label} style={{ color: 'var(--text-dark)' }}>Review before the test</span>
          <Stepper value={review} label="the review" min={0} max={15} onStep={step => setReview(r => Math.max(0, Math.min(15, r + step)))} />
        </div>
      </div>

      <p className="text-[13px] rounded-xl px-4 py-2.5 mt-4 bg-white" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
        {off.count
          ? <>Lulia skips the <b>{off.count} {off.count === 1 ? 'day' : 'days'} off</b> on your Calendar{off.names.length ? `: ${off.names.slice(0, 6).join(', ')}` : ''}. </>
          : <>No days off are marked on your Calendar yet. </>}
        <Link href="/calendar" className="font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>Mark days off</Link>
      </p>

      <div className="flex flex-wrap items-center gap-3 mt-5">
        {own ? (
          <button type="button" disabled={busy || !finish || !last} onClick={save} className="action-primary px-5 py-2.5 rounded-xl text-[14px] font-extrabold disabled:opacity-50">
            Show the year
          </button>
        ) : (
          <button type="button" disabled={busy || !finish || !last || !chosen?.codes?.length} onClick={plan}
            className="action-primary inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-[14px] font-extrabold disabled:opacity-50">
            {busy === 'plan' && <Loader2 className="w-4 h-4 animate-spin" />}
            {busy === 'plan' ? 'Lulia is planning the year...' : 'Plan the year'}
          </button>
        )}
        <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
          {busy === 'plan' ? 'The units, then the first unit’s lessons. About a minute.'
            : own ? 'No AI call.' : 'Lulia suggests the units and how many days each needs. You can change any of it.'}
        </span>
      </div>
    </section>
  );
}

function Tick({ lesson, busy, onTick }) {
  const on = Boolean(lesson.checked);
  return (
    <button type="button" role="checkbox" aria-checked={on} disabled={busy}
      aria-label={on ? `Mark ${lesson.title} as not taught` : `Mark ${lesson.title} as taught`} title={on ? 'Taught. Click to undo.' : 'Mark as taught'}
      onClick={() => onTick(lesson)}
      className="w-[18px] h-[18px] mr-1.5 rounded-full inline-flex items-center justify-center align-[-3px] disabled:opacity-50"
      style={{ background: on ? 'var(--green-bg, #DCFCE7)' : 'white', border: on ? 'none' : '1.5px solid #C5B29D' }}>
      {on && <Check className="w-3 h-3" style={{ color: 'var(--green-text, #16A34A)' }} />}
    </button>
  );
}

/** A unit's own lessons before they join the plan: what each covers and the days it would take. */
function WaitingLessons({ unit }) {
  return (
    <div className="mt-2 rounded-xl px-3 py-1 bg-white" style={{ border: '1px dashed #C5B29D' }}>
      {unit.lessons.map((lesson, index) => (
        <div key={index} className="grid grid-cols-[22px_minmax(0,1fr)_150px] gap-x-2.5 items-center py-1.5 text-[13px]"
          style={{ borderTop: index ? '1px dashed #EADFD2' : undefined, color: 'var(--text-dark)' }}>
          <span className="text-right text-[12px] font-extrabold" style={{ color: '#756A5F' }}>{index + 1}</span>
          <span>{lesson.title}{lesson.standards?.length > 0 && <small className="ml-1.5 text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>{lesson.standards.join(' ')}</small>}</span>
          <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>{lesson.from ? `${spanText(lesson.from, lesson.to)} · ` : ''}{daysText(lesson.days)}</span>
        </div>
      ))}
      <p className="text-[12px] py-1.5" style={{ color: 'var(--text-mid)', borderTop: '1px dashed #EADFD2' }}>
        These join your plan when the unit comes up. Change them with Edit on the unit, on Lessons and units.
      </p>
    </div>
  );
}

function LessonRows({ unit, busy, onStep, onTick }) {
  return (
    <div className="mt-2 rounded-xl px-3 py-1 bg-white" style={{ border: '1px solid var(--border)' }}>
      {unit.lessons.map((lesson, index) => (
        <div key={lesson.lesson_id} className="grid grid-cols-[22px_minmax(0,1fr)] sm:grid-cols-[22px_minmax(0,1fr)_112px_132px_140px] gap-x-2.5 gap-y-1 items-center py-1.5 text-[13px]"
          style={{
            borderTop: index ? '1px dashed #EADFD2' : undefined,
            color: lesson.state === 'taught' || lesson.state === 'past' ? 'var(--text-light)' : 'var(--text-dark)',
            background: lesson.state === 'now' ? '#FFF6E5' : undefined,
          }}>
          <span className="text-right text-[12px] font-extrabold" style={{ color: '#756A5F' }}>{index + 1}</span>
          <span>
            {lesson.title}
            {lesson.standards?.length > 0 && <small className="ml-1.5 text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>{lesson.standards.join(' ')}</small>}
          </span>
          <span className="text-[12px] sm:col-auto col-start-2" style={{ color: 'var(--text-mid)' }}>
            {lesson.from ? spanText(lesson.from, lesson.to) : lesson.state === 'taught' ? 'Earlier' : 'Past the last day'}
          </span>
          <span className="col-start-2 sm:col-auto">
            <Stepper value={lesson.total} label={lesson.title} max={30} disabled={busy || !lesson.can_change}
              why={lesson.can_change ? '' : lesson.why_not || 'This lesson is taught.'} onStep={step => onStep(lesson, step)} />
          </span>
          <span className="col-start-2 sm:col-auto text-[12px] font-extrabold"
            style={{ color: lesson.state === 'taught' ? '#2F5E4C' : lesson.state === 'now' ? 'var(--coral)' : 'var(--text-mid)' }}>
            <Tick lesson={lesson} busy={busy} onTick={onTick} />
            {lesson.state === 'taught' ? 'Taught' : lesson.state === 'past' ? 'Its days are past'
              : lesson.state === 'now' ? `Today${lesson.today ? ` · day ${lesson.today} of ${lesson.total}` : ''}` : ''}
            {lesson.change ? <span style={{ color: '#9F422F' }}> · {lesson.change > 0 ? '+' : ''}{lesson.change} by you</span> : null}
          </span>
        </div>
      ))}
      <p className="text-[12px] py-1.5" style={{ color: 'var(--text-mid)', borderTop: '1px dashed #EADFD2' }}>
        Tick a lesson when it&apos;s taught, and the lessons after it move up. A taught lesson can&apos;t change. A lesson in a week
        already built changes through How did this week go? on Next Week.
      </p>
    </div>
  );
}

function Row({ colour, swatch, name, codes, status, when, days, children, tail, faded }) {
  return (
    <div className="grid grid-cols-[8px_minmax(0,1fr)] sm:grid-cols-[8px_minmax(0,1fr)_150px_150px_58px] gap-x-3.5 gap-y-1 items-center py-3"
      style={{ borderTop: '1px solid var(--border)', color: faded ? 'var(--text-mid)' : 'var(--text-dark)' }}>
      <span className="self-stretch w-2 rounded" style={{ background: swatch || colour }} />
      <div>
        <div className="text-[14.5px] font-extrabold" style={{ color: faded ? 'var(--text-mid)' : 'var(--text-dark)' }}>{name}{codes}</div>
        {status && <div className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{status}</div>}
      </div>
      <div className="col-start-2 sm:col-auto text-[13px] font-bold">{when}{days && <small className="block text-[12px] font-semibold" style={{ color: 'var(--text-mid)' }}>{days}</small>}</div>
      <div className="col-start-2 sm:col-auto">{children}</div>
      <div className="col-start-2 sm:col-auto flex gap-0.5">{tail}</div>
    </div>
  );
}

export default function YearPlan({ classId, courseName, onCourseStandards, onAddUnit }) {
  const [year, setYear] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [problem, setProblem] = useState('');
  const [undo, setUndo] = useState(null);
  const [said, setSaid] = useState('');
  const [openUnits, setOpenUnits] = useState({});
  const [editing, setEditing] = useState(false);
  const [replanning, setReplanning] = useState(false);
  const [taughtOpen, setTaughtOpen] = useState('');
  const [nowOpen, setNowOpen] = useState('');
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  async function load() {
    setError('');
    try {
      const data = await apiFetch(`/api/v1/year-plan?class_id=${classId}&today=${localToday()}`);
      if (alive.current) setYear(data);
    } catch (e) {
      if (alive.current) setError(plainError(e, 'Lulia couldn’t load this class’s year.'));
    }
  }
  useEffect(() => { setYear(null); load(); }, [classId]);   // eslint-disable-line react-hooks/exhaustive-deps

  /** Run a change, show the year it leaves, and keep how to undo it. */
  async function run(kind, call, after, undoWith = null) {
    setBusy(kind);
    setProblem('');
    setSaid('');
    try {
      const data = await call();
      if (!alive.current) return;
      if (data && data.units !== undefined) setYear(data);
      setUndo(undoWith);
      if (after) after(data);
    } catch (e) {
      if (alive.current) setProblem(plainError(e, 'Lulia couldn’t make that change. Try again.'));
    } finally {
      if (alive.current) setBusy('');
    }
  }

  function putUnits(units, message) {
    const before = waitingUnits(year);
    run('units', () => apiFetch('/api/v1/year-plan/units', {
      method: 'PUT', body: JSON.stringify({ class_id: classId, units, today: localToday() }),
    }), null, { message, units: before });
  }

  function putSettings(change, message) {
    const before = { finish: year.settings.finish, last_day: year.settings.last_day, review_days: year.settings.review_days, late_ok: year.settings.late_ok };
    run('settings', () => apiFetch('/api/v1/year-plan/settings', {
      method: 'PUT', body: JSON.stringify({ class_id: classId, ...before, ...change, today: localToday() }),
    }), () => setEditing(false), message ? { message, settings: before } : null);
  }

  function undoLast() {
    const last = undo;
    if (!last) return;
    if (last.units) {
      run('units', () => apiFetch('/api/v1/year-plan/units', { method: 'PUT', body: JSON.stringify({ class_id: classId, units: last.units, today: localToday() }) }));
    } else if (last.settings) {
      run('settings', () => apiFetch('/api/v1/year-plan/settings', { method: 'PUT', body: JSON.stringify({ class_id: classId, ...last.settings, today: localToday() }) }));
    } else if (last.lesson) {
      stepLesson(last.lesson, -last.step, false);
    } else if (last.taughtKey) {
      putTaught(last.taughtKey, last.restore, {}, null);
    } else if (last.nowKey) {
      run('now', () => apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(last.nowKey)}/now`, {
        method: 'PUT', body: JSON.stringify({ class_id: classId, now: false, today: localToday() }),
      }));
    }
  }

  /** Teach it now (Phase 168): the unit's lessons go into the plan ahead of the written units nobody has started. */
  function teachNow(unit, choice) {
    const ahead = namesText([...(unit.teach?.passes || []), ...(unit.teach?.waiting || [])]);
    run('now', () => apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(unit.key)}/now`, {
      method: 'PUT', body: JSON.stringify({ class_id: classId, now: true, ...choice, today: localToday() }),
    }), data => {
      setNowOpen('');
      const placed = (data?.units || []).find(item => item.written && item.key === unit.key);
      if (placed) setOpenUnits(prev => ({ ...prev, [placed.id]: true }));
    }, { message: ahead ? `${unit.name} comes before ${ahead} now.` : `${unit.name} is next now.`, nowKey: unit.key });
  }

  /** Already taught (Phase 166), or Put it back: the unit's standards marks and its place among the units still to come. */
  function putTaught(key, taught, choice, undoWith, after = null) {
    run('taught', () => apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(key)}/taught`, {
      method: 'PUT', body: JSON.stringify({ class_id: classId, taught, ...choice, today: localToday() }),
    }), after, undoWith);
  }

  function markTaught(unit, choice) {
    putTaught(unit.key, true, choice, { message: `Marked ${unit.name} as taught.`, taughtKey: unit.key, restore: false },
      () => setTaughtOpen(''));
  }

  function putBack(item) {
    putTaught(item.key, false, {}, { message: `Put ${item.name} back in the year.`, taughtKey: item.key, restore: true });
  }

  function stepLesson(lesson, step, keep = true) {
    run('lesson', () => apiFetch('/api/v1/next-week/lesson-days', {
      method: 'PUT', body: JSON.stringify({ class_id: classId, lesson_id: lesson.lesson_id, step, week_start: year.monday, weeks: 4 }),
    }).then(result => { if (alive.current) setSaid(result?.said || ''); return apiFetch(`/api/v1/year-plan?class_id=${classId}&today=${localToday()}`); }),
    null, keep ? { message: `${lesson.title}: one day ${step > 0 ? 'more' : 'fewer'}.`, lesson, step } : null);
  }

  function tickLesson(lesson) {
    run('tick', () => apiFetch(`/api/v1/classes/${classId}/pacing/progress/${lesson.lesson_id}`, {
      method: 'PUT',
      body: JSON.stringify({ revision: year.revision, periods_taught: lesson.periods_taught || 0, status: lesson.checked ? 'pending' : 'completed' }),
    }).then(() => apiFetch(`/api/v1/year-plan?class_id=${classId}&today=${localToday()}`)),
    null, null);
  }

  function writeUnit(unit) {
    run(`write:${unit.key}`, () => apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(unit.key)}/lessons`, {
      method: 'POST', body: JSON.stringify({ class_id: classId, today: localToday() }),
    }), () => setOpenUnits(prev => ({ ...prev, [unit.key]: true })));
  }

  function applyFix(fix) {
    if (fix.kind === 'unit') putUnits(waitingUnits(year).map(u => (u.key === fix.key ? { ...u, days: fix.to } : u)), `${fix.name} has ${daysText(fix.to)} now.`);
    else if (fix.kind === 'review') putSettings({ review_days: fix.to }, `The review has ${daysText(fix.to)} now.`);
    else putSettings({ late_ok: true }, 'The review runs past your finish date.');
  }

  if (error) {
    return (
      <div role="alert" className="rounded-card p-5" style={{ background: 'var(--red-bg, #FEF2F2)', border: '1px solid var(--border)' }}>
        <p className="text-[14px] font-bold" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>
        <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>Everything you saved is still there.</p>
        <button type="button" onClick={load} className="action-secondary mt-3 px-4 py-2 rounded-xl text-[13px] font-semibold">Try again</button>
      </div>
    );
  }
  if (!year) {
    return (
      <div className="flex items-center justify-center py-12" role="status" aria-label="Loading the year">
        <Loader2 className="w-8 h-8 animate-spin" style={{ color: 'var(--coral)' }} />
      </div>
    );
  }
  if (!year.planned || replanning) {
    return (
      <div className="space-y-3">
        {problem && <p role="alert" className="text-[13px] rounded-lg px-3 py-2" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>{problem}</p>}
        {replanning && !year.setup ? (
          <ReplanLoader classId={classId} year={year} onLoaded={setup => setYear(prev => ({ ...prev, setup }))} onFail={setProblem} />
        ) : (
          <Setup year={year} classId={classId} courseName={courseName} onCourseStandards={onCourseStandards} busy={busy} run={run} onPlanned={() => setReplanning(false)} />
        )}
        {replanning && (
          <button type="button" onClick={() => setReplanning(false)} className="text-[13px] font-bold underline" style={{ color: 'var(--text-mid)' }}>
            Keep the year as it is
          </button>
        )}
      </div>
    );
  }

  const colours = colourOf(year.units);
  const fit = fitLine(year);
  const waiting = waitingUnits(year);
  const before = year.units.filter(unit => !unit.after_test || unit.written);
  const after = year.units.filter(unit => unit.after_test && !unit.written);
  const movable = unit => !unit.written;

  function unitRow(unit) {
    const keyIndex = waiting.findIndex(u => u.key === unit.key);
    const mine = !unit.written && (unit.lessons || []).length > 0;
    const range = unitDayRange(unit);
    const canMarkTaught = !unit.written && !unit.review_of && year.can_plan;
    const canTeachNow = !unit.written && year.can_plan && Boolean(unit.teach?.can);
    const showLessons = (unit.written || mine) && (unit.state === 'now' || openUnits[unit.id]);
    const writing = busy === `write:${unit.key}`;
    return (
      <div key={unit.id}>
        <Row colour={colours[unit.id]} faded={unit.state === 'taught'}
          name={unit.name} codes={<Codes codes={unit.codes} />}
          status={(
            <>
              {unitStatus(unit)}
              {unit.can_write && (
                <button type="button" disabled={Boolean(busy)} onClick={() => writeUnit(unit)}
                  className="ml-2 inline-flex items-center gap-1 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                  {writing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  {writing ? 'Writing its lessons...' : mine ? 'Add its lessons to your plan now' : 'Write its lessons now'}
                </button>
              )}
              {(unit.written || mine) && unit.state !== 'now' && (
                <button type="button" onClick={() => setOpenUnits(prev => ({ ...prev, [unit.id]: !prev[unit.id] }))}
                  className="ml-2 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                  {openUnits[unit.id] ? 'Hide its lessons' : 'Show its lessons'}
                </button>
              )}
              {canTeachNow && (
                <button type="button" disabled={Boolean(busy)} aria-expanded={nowOpen === unit.key}
                  onClick={() => { setTaughtOpen(''); setNowOpen(open => (open === unit.key ? '' : unit.key)); }}
                  className="ml-2 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                  {teachLabel(unit)}
                </button>
              )}
              {canMarkTaught && (
                <button type="button" disabled={Boolean(busy)} aria-expanded={taughtOpen === unit.key}
                  onClick={() => { setNowOpen(''); setTaughtOpen(open => (open === unit.key ? '' : unit.key)); }}
                  className="ml-2 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                  Already taught
                </button>
              )}
            </>
          )}
          when={unit.from ? spanText(unit.from, unit.to) : '—'}
          days={unit.written || mine ? `${daysText(unit.days)}, set by its lessons` : daysText(unit.days)}
          tail={movable(unit) && (
            <>
              <button type="button" disabled={Boolean(busy) || keyIndex <= 0} aria-label={`Move ${unit.name} up`}
                onClick={() => putUnits(moveUnit(waiting, unit.key, -1), `Moved ${unit.name} up.`)}
                className="w-6 h-6 inline-flex items-center justify-center rounded-md bg-white disabled:opacity-35" style={{ border: '1px solid var(--border)' }}>
                <ArrowUp className="w-3 h-3" />
              </button>
              <button type="button" disabled={Boolean(busy) || keyIndex < 0 || keyIndex >= waiting.length - 1} aria-label={`Move ${unit.name} down`}
                onClick={() => putUnits(moveUnit(waiting, unit.key, 1), `Moved ${unit.name} down.`)}
                className="w-6 h-6 inline-flex items-center justify-center rounded-md bg-white disabled:opacity-35" style={{ border: '1px solid var(--border)' }}>
                <ArrowDown className="w-3 h-3" />
              </button>
              <button type="button" disabled={Boolean(busy)} aria-label={`Take ${unit.name} out of the year`}
                onClick={() => putUnits(waiting.filter(u => u.key !== unit.key), `Took ${unit.name} out of the year.`)}
                className="w-6 h-6 inline-flex items-center justify-center rounded-md bg-white disabled:opacity-35" style={{ border: '1px solid var(--border)' }}>
                <X className="w-3 h-3" />
              </button>
            </>
          )}>
          {unit.written || mine ? null : (
            <Stepper value={unit.days} label={unit.name} min={range.min} max={range.max} disabled={Boolean(busy)}
              onStep={step => putUnits(stepUnit(waiting, unit.key, step), `${unit.name}: ${daysText(unit.days + step)}.`)} />
          )}
        </Row>
        {canTeachNow && nowOpen === unit.key && (
          <div className="pl-[22px]">
            <TeachNow unit={unit} busy={busy === 'now'} onConfirm={choice => teachNow(unit, choice)} onCancel={() => setNowOpen('')} />
          </div>
        )}
        {canMarkTaught && taughtOpen === unit.key && (
          <div className="pl-[22px]">
            <AlreadyTaught unit={unit} units={year.units} hasTest={year.settings.finish > year.today} busy={busy === 'taught'}
              onConfirm={choice => markTaught(unit, choice)} onCancel={() => setTaughtOpen('')} />
          </div>
        )}
        {showLessons && (
          <div className="pl-[22px] pb-2">
            {unit.written ? <LessonRows unit={unit} busy={Boolean(busy)} onStep={stepLesson} onTick={tickLesson} /> : <WaitingLessons unit={unit} />}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {fit && (
        <div role="status" className="rounded-[14px] px-4 py-3 text-[13.5px]" style={TONES[fit.tone]}>
          <p style={{ color: 'var(--text-dark)' }}>
            {fit.lead && <b>{fit.lead} </b>}{fit.text}
            {fit.tone === 'quiet' && year.fit.late_ok && (
              <button type="button" disabled={Boolean(busy)} onClick={() => putSettings({ late_ok: false }, null)} className="ml-2 font-extrabold underline" style={{ color: 'var(--coral)' }}>
                Show the fixes again
              </button>
            )}
            {undo && (
              <span className="ml-2">
                <button type="button" disabled={Boolean(busy)} onClick={undoLast} className="font-extrabold underline" style={{ color: 'var(--coral)' }}>Undo</button>
                <span className="ml-1.5 text-[12px]" style={{ color: 'var(--text-mid)' }}>{undo.message}</span>
              </span>
            )}
          </p>
          {fit.tone === 'ask' && year.fixes.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {year.fixes.map(fix => (
                <button key={fix.kind + (fix.key || '')} type="button" disabled={Boolean(busy)} onClick={() => applyFix(fix)}
                  className="rounded-[9px] px-2.5 py-1 text-[12px] font-extrabold bg-white disabled:opacity-50" style={{ border: '1px solid #C5B29D', color: 'var(--text-dark)' }}>
                  {fixLabel(fix, year)}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
      {(problem || said || year.note) && (
        <p role={problem ? 'alert' : 'status'} className="text-[13px] rounded-lg px-3 py-2"
          style={problem ? { background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' } : { background: 'var(--cream, #FBF3E8)', color: 'var(--text-dark)' }}>
          {problem || said || year.note}
        </p>
      )}

      <section className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Rest of the year</h2>
          <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
            {shortDate(year.from || year.monday)} – {shortDate(year.settings.last_day)} · {year.school_days} school days, {year.to_finish} of them before {shortDate(year.settings.finish)}
          </span>
          <span className="ml-auto flex gap-3 text-[12.5px] font-extrabold">
            <button type="button" onClick={() => setEditing(e => !e)} className="underline underline-offset-2" style={{ color: 'var(--coral)' }}>Change the dates</button>
            {year.can_plan && (
              <button type="button" disabled={Boolean(busy)} onClick={() => setReplanning(true)} className="underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                Plan the units again
              </button>
            )}
          </span>
        </div>
        {editing && (
          <div className="mt-3">
            <DatesForm settings={year.settings} busy={Boolean(busy)} onCancel={() => setEditing(false)}
              onSave={values => putSettings(values, 'The dates changed.')} />
          </div>
        )}
        {year.earlier?.length > 0 && (
          <p className="text-[12px] mt-3" style={{ color: 'var(--text-mid)' }}>Earlier this year: {year.earlier.join(', ')}</p>
        )}
        {year.taught_units?.length > 0 && (
          <p className={`text-[12px] ${year.earlier?.length ? 'mt-1' : 'mt-3'}`} style={{ color: 'var(--text-mid)' }}>
            Already taught:{' '}
            {year.taught_units.map((item, index) => (
              <span key={item.key}>
                {index > 0 && ' · '}
                <span style={{ color: 'var(--text-dark)' }}>{item.name}</span>
                {item.review && ' (review later)'}{' '}
                <button type="button" disabled={Boolean(busy)} onClick={() => putBack(item)}
                  className="font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>Put it back</button>
              </span>
            ))}
          </p>
        )}
        <div className="mt-2"><Strip year={year} colours={colours} /></div>
      </section>

      <section className="rounded-card px-5 pt-4 pb-2" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 pb-2">
          <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Units</h2>
          {year.can_plan && onAddUnit && (
            <button type="button" disabled={Boolean(busy)} onClick={() => onAddUnit(null)}
              className="text-[12.5px] font-extrabold underline underline-offset-2 order-last sm:order-none" style={{ color: 'var(--coral)' }}>
              Add a unit
            </button>
          )}
          <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
            {year.can_plan
              ? 'Lessons are written for the unit you are on and the next one. Change a lesson’s days or a unit’s, and everything after moves.'
              : `From your ${year.kind === 'hmh' ? 'HMH lessons' : 'calendar'}. Change a lesson’s days, and everything after moves.`}
          </span>
        </div>
        {before.map(unitRow)}
        {year.spare && (
          <Row swatch={SPARE} faded name="Spare" status="Room for a lesson that runs long. A check-in takes from here first."
            when={spanText(year.spare.from, year.spare.to)} days={daysText(year.spare.days).replace('day', 'school day')} />
        )}
        {year.review && (
          <Row colour="var(--coral)" name="Review for the state test"
            status={year.review.late ? `Runs past your finish date, ${shortDate(year.settings.finish)}.` : `Held to end on your finish date, ${shortDate(year.settings.finish)}.`}
            when={year.review.from ? spanText(year.review.from, year.review.to) : '—'} days={daysText(year.review.days).replace('day', 'school day')}>
            <Stepper value={year.review.days} label="the review" min={1} max={15} disabled={Boolean(busy)}
              onStep={step => putSettings({ review_days: year.review.days + step }, `The review has ${daysText(year.review.days + step)} now.`)} />
          </Row>
        )}
        {after.map(unitRow)}
        <Row swatch="#D9CEBF" faded name="After the test"
          status={(
            <>
              {year.open ? 'Open. Choose a unit nearer the time, or add one now. ' : 'Planned to the last day. '}
              {year.can_plan && onAddUnit && (
                <button type="button" disabled={Boolean(busy)} onClick={() => onAddUnit('after_test')}
                  className="font-extrabold underline underline-offset-2 text-[12.5px]" style={{ color: 'var(--coral)' }}>Add a unit</button>
              )}
            </>
          )}
          when={year.open ? spanText(year.open.from, year.open.to) : '—'}
          days={year.open ? daysText(year.open.days).replace('day', 'school day') : null} />
      </section>

      {year.moved?.length > 0 && (
        <section className="rounded-card px-5 py-4" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex flex-wrap items-baseline gap-x-4">
            <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Why the year moved</h2>
            <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>From How did this week go? on Next Week, and the days you gave lessons</span>
          </div>
          <ol className="mt-2">
            {year.moved.map((item, index) => (
              <li key={index} className="grid grid-cols-[92px_minmax(0,1fr)_70px] gap-2.5 py-1.5 text-[13px]" style={{ borderTop: index ? '1px solid var(--border)' : undefined }}>
                <span className="font-bold" style={{ color: 'var(--text-mid)' }}>{item.date ? weekdayDate(item.date) : ''}</span>
                <span style={{ color: 'var(--text-dark)' }}>{item.text}</span>
                <b className="text-right" style={{ color: item.days > 0 ? '#9F422F' : '#2F5E4C' }}>
                  {item.days > 0 ? '+' : '−'}{daysText(Math.abs(item.days))}
                </b>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}

function ReplanLoader({ classId, onLoaded, onFail }) {
  useEffect(() => {
    apiFetch(`/api/v1/year-plan/setup?class_id=${classId}&today=${localToday()}`).then(onLoaded).catch(e => onFail(plainError(e, 'Lulia couldn’t load your units.')));
  }, [classId]);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="flex items-center justify-center py-12" role="status" aria-label="Loading your units">
      <Loader2 className="w-8 h-8 animate-spin" style={{ color: 'var(--coral)' }} />
    </div>
  );
}
