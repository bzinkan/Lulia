'use client';
// Today's lesson and its sheets, at the top of the Today page (Phase 167). It reads the days the Calendar reads, so
// the lesson, the sheets and their Printed marks are the Calendar's. A sheet prints through the same Print window
// every print uses (decision 39). A class with nothing planned gets its first steps here, never an empty box.
import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Check, Printer, ChevronRight, PenLine, CalendarDays, BookOpen } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import MaterialBadge from '@/components/MaterialBadge';
import PrintDialog from '@/components/PrintDialog';
import MakeForLesson from '@/components/next-week/MakeForLesson';
import { LessonModal } from '@/components/calendar/CalendarModals';
import { materialKind, iso, addDays, currentSchoolWeek, fromIso } from '@/components/calendar/calendarShared';
import { inLessonOrder } from '@/lib/materialKinds.mjs';
import { fromToday } from '@/lib/materialView.mjs';
import { dayWords } from '@/lib/printShelf.mjs';
import { dayOf } from '@/lib/planAhead.mjs';
import { cardTitle, focusDay, isOff, nextToPrint, stripDay, weekIsEmpty } from '@/lib/todayPage.mjs';

const CARD = { background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' };
const LABEL = 'text-[11px] font-extrabold uppercase tracking-wider';

function Material({ m, first, onPrint }) {
  const { environment } = useClassContext();
  const [kind, , label] = materialKind(m.output_template_id, m.delivery, m.job, environment);
  const printed = !!m.printed_at;
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl px-3 py-2.5" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <Link href={`/assignments/${m.assignment_id}${fromToday()}`} className="flex items-center gap-2.5 min-w-0 flex-1 basis-[220px]"
        style={{ color: 'var(--text-dark)' }}>
        <MaterialBadge kind={kind} size={28} />
        <span className="min-w-0">
          <span className="block text-[14px] font-bold truncate hover:underline">{m.title || label}</span>
          <span className="block text-[12px] font-semibold" style={{ color: 'var(--text-light)' }}>{label}</span>
        </span>
      </Link>
      {m.printable ? (
        <span className="flex items-center gap-2.5 flex-shrink-0">
          {printed && (
            <span className="inline-flex items-center gap-1 text-[12px] font-bold" style={{ color: 'var(--green-text)' }}>
              <Check className="w-3.5 h-3.5" aria-hidden="true" /> Printed {dayWords(m.printed_at)}
            </span>
          )}
          <button type="button" onClick={() => onPrint(m)} aria-label={`Print ${label}: ${m.title || ''}`}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px] font-bold ${first ? 'action-primary' : ''}`}
            style={first ? { border: 'none', cursor: 'pointer' }
              : { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)', cursor: 'pointer' }}>
            <Printer className="w-4 h-4" aria-hidden="true" /> {printed ? 'Print again' : 'Print'}
          </button>
        </span>
      ) : (
        <Link href={`/assignments/${m.assignment_id}${fromToday()}`} className="inline-flex items-center gap-1 flex-shrink-0 rounded-xl px-3 py-2 text-[13px] font-bold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
          Open <ChevronRight className="w-4 h-4" aria-hidden="true" />
        </Link>
      )}
    </li>
  );
}

/** A class with nothing planned: what to do first, in place of an empty card. */
function FirstSteps({ className, when }) {
  const { environment } = useClassContext();
  const steps = [
    { href: '/create', Icon: PenLine, title: 'Make something now', body: environment === 'high_school' ? 'Make a problem set, slides or a quiz for this period.' : 'A worksheet, slides or a quiz from a topic, in about a minute.' },
    { href: '/next-week', Icon: CalendarDays, title: 'Plan a week', body: 'Choose what the week covers. Lulia drafts each day’s lesson and its sheets.' },
    { href: '/curriculum', Icon: BookOpen, title: 'Set up what you teach from', body: 'Your pacing guide, your textbook or your state’s standards.' },
  ];
  return (
    <div>
      <h3 className="font-serif text-[20px] leading-snug" style={{ color: 'var(--text-dark)' }}>
        Nothing is planned for {className || 'this class'} {when}
      </h3>
      <p className="text-[14px] mt-1 mb-3" style={{ color: 'var(--text-mid)' }}>Start with whichever you need first.</p>
      <ul className="grid gap-2.5" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 200px), 1fr))' }}>
        {steps.map(({ href, Icon, title, body }, i) => (
          <li key={href}>
            <Link href={href} className="hover-lift block h-full rounded-xl px-3.5 py-3"
              style={{ background: 'white', border: `1px solid ${i === 0 ? 'var(--coral)' : 'var(--border)'}` }}>
              <Icon className="w-5 h-5 mb-1.5" style={{ color: 'var(--coral)' }} aria-hidden="true" />
              <span className="block text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{title} ›</span>
              <span className="block text-[12.5px] mt-0.5 leading-snug" style={{ color: 'var(--text-mid)' }}>{body}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function WeekStrip({ days, todayIso, focusIso }) {
  return (
    <ol aria-label="This week" className="grid grid-cols-5 gap-1.5 mt-4 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
      {days.map((day) => {
        const d = fromIso(day.date);
        const { title, note, off } = stripDay(day, todayIso);
        const isToday = day.date === todayIso;
        return (
          <li key={day.date} className="min-w-0">
            <Link href={`/calendar?week=${days[0].date}`} title="Open this week on the Calendar"
              className="block h-full rounded-[10px] px-2 py-1.5 min-w-0"
              style={{ background: day.date === focusIso ? 'white' : 'var(--cream)', border: isToday ? '2px solid var(--coral)' : '1px solid var(--border)' }}>
              <span className="block text-[10px] font-extrabold uppercase tracking-wider" style={{ color: isToday ? 'var(--coral)' : 'var(--text-light)' }}>
                {d.toLocaleDateString('en-US', { weekday: 'short' })} {d.getDate()}
              </span>
              <span className="block text-[12px] font-bold leading-tight line-clamp-2 mt-0.5 break-words" style={{ color: off ? 'var(--text-light)' : 'var(--text-dark)' }}>
                {title || '—'}
              </span>
              {note && <span className="block text-[10.5px] font-semibold mt-0.5 truncate" style={{ color: 'var(--text-mid)' }}>{note}</span>}
            </Link>
          </li>
        );
      })}
    </ol>
  );
}

export default function TodayLesson() {
  const { activeClassId, activeClass, teacherId } = useClassContext();
  const [days, setDays] = useState(null);
  const [failed, setFailed] = useState(false);
  const [printing, setPrinting] = useState(null);
  const [lessonOpen, setLessonOpen] = useState(false);
  const monday = useMemo(() => currentSchoolWeek(), []);
  const todayIso = iso(new Date());

  const load = useCallback(async () => {
    if (!teacherId || !activeClassId) return;
    setFailed(false);
    try {
      const data = await apiFetch(`/api/v1/teacher-calendar/days?start=${iso(monday)}&end=${iso(addDays(monday, 4))}&class_id=${activeClassId}`);
      setDays(data.days);
    } catch {
      setFailed(true);       // never an empty card: a week that could not be read is not a week with nothing in it
    }
  }, [teacherId, activeClassId, monday]);

  useEffect(() => { load(); }, [load]);

  const { day, isToday } = focusDay(days, todayIso);
  const weekday = day ? fromIso(day.date).toLocaleDateString('en-US', { weekday: 'long' }) : '';
  const lesson = day?.lesson || null;
  const materials = day ? inLessonOrder(day.materials) : [];
  const first = nextToPrint(materials);

  let body;
  if (failed) {
    body = (
      <div role="alert">
        <p className="text-[14px]" style={{ color: 'var(--text-dark)' }}>Lulia could not load this week’s lessons. They are still saved.</p>
        <button type="button" onClick={load} className="action-primary mt-3 rounded-xl px-4 py-2 text-[13px] font-bold" style={{ border: 'none', cursor: 'pointer' }}>Try again</button>
      </div>
    );
  } else if (!days) {
    body = <div className="h-[150px] rounded-xl animate-pulse" style={{ background: 'var(--border)', opacity: 0.4 }} />;
  } else if (weekIsEmpty(days)) {
    body = <FirstSteps className={activeClass?.name} when={isToday ? 'this week' : 'next week'} />;
  } else if (day && isOff(day)) {
    body = (
      <p className="font-serif text-[20px] py-4" style={{ color: 'var(--text-mid)' }}>
        No school {isToday ? 'today' : `on ${weekday}`}{day.school.label ? `: ${day.school.label}` : ''}.
      </p>
    );
  } else if (lesson) {
    const iCan = (lesson.learning_objectives || [])[0] || lesson.objective;
    body = (
      <div>
        <h3 className="font-serif text-[24px] leading-tight" style={{ color: 'var(--text-dark)' }}>{lesson.title}</h3>
        {iCan && <p className="text-[14px] mt-1 leading-snug" style={{ color: 'var(--text-mid)' }}>{iCan}</p>}
        <div className="flex flex-wrap items-center gap-1.5 mt-2">
          {lesson.standards.slice(0, 4).map((code) => (
            <span key={code} className="text-[11px] font-bold px-2 py-0.5 rounded-md" style={{ background: 'rgba(107,160,138,0.14)', color: '#3F6B59' }}>{code}</span>
          ))}
          <button type="button" onClick={() => setLessonOpen(true)} className="text-[13px] font-bold underline underline-offset-2"
            style={{ color: 'var(--coral)', background: 'none', border: 'none', cursor: 'pointer' }}>
            The whole lesson ›
          </button>
        </div>
        {(lesson.practice || []).map((line, i) => (
          <p key={i} className="text-[13px] font-semibold mt-2" style={{ color: 'var(--text-mid)' }}>Practice on {line.site_name}: {line.what}</p>
        ))}

        <p className={`${LABEL} mt-4 mb-2`} style={{ color: 'var(--text-light)' }}>{isToday ? 'For today' : `For ${weekday}`}</p>
        {materials.length ? (
          <ul className="space-y-2">
            {materials.map((m) => <Material key={m.assignment_id} m={m} first={first?.assignment_id === m.assignment_id} onPrint={setPrinting} />)}
          </ul>
        ) : (
          <>
            <p className="text-[13.5px] mb-2" style={{ color: 'var(--text-mid)' }}>Nothing is made for this lesson yet.</p>
            <MakeForLesson classId={activeClassId} dayName={weekday}
              target={{ day: day.date, ...(lesson.plan_id ? { plan: lesson.plan_id } : {}) }} />
          </>
        )}
      </div>
    );
  } else if (day?.planned) {
    body = (
      <div>
        <h3 className="font-serif text-[22px] leading-tight" style={{ color: 'var(--text-dark)' }}>{day.planned.title}</h3>
        {day.planned.of > 1 && <p className="text-[13px] font-bold mt-0.5" style={{ color: 'var(--text-mid)' }}>{dayOf(day.planned)}</p>}
        <p className="text-[14px] mt-2" style={{ color: 'var(--text-mid)' }}>
          This lesson is on your plan, and its day plan and sheets are not made yet.{' '}
          <Link href={`/next-week?week=${iso(monday)}`} className="font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>Make this week in Next Week ›</Link>
        </p>
      </div>
    );
  } else {
    body = (
      <div>
        <p className="text-[15px]" style={{ color: 'var(--text-dark)' }}>No lesson is planned for {isToday ? 'today' : weekday}.</p>
        {materials.length > 0 && (
          <ul className="space-y-2 mt-3">
            {materials.map((m) => <Material key={m.assignment_id} m={m} first={first?.assignment_id === m.assignment_id} onPrint={setPrinting} />)}
          </ul>
        )}
        <p className="flex flex-wrap gap-x-5 gap-y-1 mt-3 text-[14px] font-bold">
          <Link href="/create" className="underline underline-offset-2" style={{ color: 'var(--coral)' }}>Make something for {isToday ? 'today' : weekday} ›</Link>
          <Link href={`/next-week?week=${iso(monday)}`} className="underline underline-offset-2" style={{ color: 'var(--coral)' }}>Plan this week ›</Link>
        </p>
      </div>
    );
  }

  return (
    <section aria-labelledby="today-lesson" className="rounded-card p-5 sm:p-6" style={CARD}>
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
        <h2 id="today-lesson" className={LABEL} style={{ color: 'var(--teal, #4E8C96)' }}>
          {day ? cardTitle(isToday, weekday) : 'Today’s lesson'}
          {day && !isToday && <span className="ml-1.5 normal-case tracking-normal font-semibold" style={{ color: 'var(--text-light)' }}>{dayWords(day.date)}</span>}
        </h2>
        <Link href="/calendar" className="text-[13px] font-semibold" style={{ color: 'var(--coral)' }}>The whole week ›</Link>
      </div>
      {body}
      {days && !failed && !weekIsEmpty(days) && <WeekStrip days={days} todayIso={todayIso} focusIso={day?.date} />}

      {lessonOpen && lesson && (
        <LessonModal date={day.date} lesson={lesson} className={activeClass?.name} classId={activeClassId} onClose={() => setLessonOpen(false)}
          guideId={day.materials.find((m) => m.output_template_id === 'teacher_guide')?.assignment_id || null} />
      )}
      {printing && (
        <PrintDialog assignmentId={printing.assignment_id} title={printing.title} defaultClassId={activeClassId}
          onClose={() => setPrinting(null)} onPrinted={load} />
      )}
    </section>
  );
}
