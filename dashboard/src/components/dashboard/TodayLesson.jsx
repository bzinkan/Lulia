'use client';
// Today's lesson and its sheets, at the top of the Today page (Phase 167). It reads the days the Calendar reads, so
// the lesson, the sheets and their Printed marks are the Calendar's. A sheet prints through the same Print window
// every print uses (decision 39). A class with nothing planned gets its first steps here, never an empty box.
import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Clock3, Play, ChevronRight, PenLine, CalendarDays, BookOpen } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { BeforeClass, MaterialCards, LessonArt, isTeachingDeck, useLessonArt } from './LessonMaterials';
import NightLab from '@/components/sheets/NightLab';
import BoardView from '@/components/BoardView';
import PrintDialog from '@/components/PrintDialog';
import MakeForLesson from '@/components/next-week/MakeForLesson';
import { LessonModal } from '@/components/calendar/CalendarModals';
import { iso, addDays, currentSchoolWeek, fromIso } from '@/components/calendar/calendarShared';
import { inLessonOrder } from '@/lib/materialKinds.mjs';
import { dayOf } from '@/lib/planAhead.mjs';
import { cardTitle, focusDay, isOff, stripDay, weekIsEmpty } from '@/lib/todayPage.mjs';

import styles from './Fieldnotes.module.css';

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
      <ul className={styles.firstSteps}>
        {steps.map(({ href, Icon, title, body }) => (
          <li key={href}>
            <Link href={href} className={styles.firstStep}>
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
    <ol aria-label="School week" className={styles.days}>
      {days.map(day => {
        const date = fromIso(day.date);
        const { title, note } = stripDay(day, todayIso);
        return (
          <li key={day.date}>
            <Link href={`/calendar?week=${days[0].date}`} title="Open this week on the Calendar"
              className={day.date === focusIso ? styles.selected : undefined}>
              <time dateTime={day.date} aria-current={day.date === todayIso ? 'date' : undefined}>
                {date.toLocaleDateString('en-US', { weekday: 'short', day: 'numeric', month: 'short' })}
              </time>
              <strong>{title || '—'}</strong>
              {note && <small>{note}</small>}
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
  const [presenting, setPresenting] = useState(false);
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
  const phases = (lesson?.procedures || []).filter((phase) => phase.phase);
  const hasDurations = phases.length > 0 && phases.every((phase) => Number.isFinite(phase.duration_minutes) && phase.duration_minutes > 0);
  const lessonMinutes = hasDurations ? phases.reduce((total, phase) => total + phase.duration_minutes, 0) : null;
  const deck = materials.find(isTeachingDeck);
  const guideId = materials.find(m => m.output_template_id === 'teacher_guide')?.assignment_id;
  const art = useLessonArt(failed || isOff(day) ? [] : materials);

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
    const objective = lesson.learning_objectives?.[0] || lesson.objective;
    body = (
      <div className={styles.hero}>
        <div className={styles.intro}>
          <div className={styles.meta}>
            <span id="today-lesson">{isToday ? cardTitle(true, weekday) : fromIso(day.date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}</span>
            {lessonMinutes && <span><Clock3 size={15} />{lessonMinutes} min</span>}
            {lesson.standards?.slice(0, 4).map(code => <span key={code}>{code}</span>)}
          </div>
          <h1>{lesson.title}</h1>
          {objective && <p>{objective}</p>}
          {(lesson.practice || []).map((line, i) => (
            <p key={i}>Practice on {line.site_name}: {line.what}</p>
          ))}
          <div className={styles.buttons}>
            <button type="button" className="action-primary" onClick={() => setLessonOpen(true)}>
              <BookOpen size={17} /> Open lesson
            </button>
            {(deck || guideId || objective || phases.length > 0) && (
              <button type="button" className="action-secondary" onClick={() => setPresenting(true)}>
                <Play size={16} /> Present
              </button>
            )}
          </div>
        </div>
        <LessonArt art={art} />
      </div>
    );
  } else if (day?.planned) {
    body = (
      <div>
        <h3 className="font-serif text-[22px] leading-tight" style={{ color: 'var(--text-dark)' }}>{day.planned.title}</h3>
        {day.planned.of > 1 && <p className="text-[13px] font-bold mt-0.5" style={{ color: 'var(--text-mid)' }}>{dayOf(day.planned)}</p>}
        <p className="text-[14px] mt-2" style={{ color: 'var(--text-mid)' }}>
          This lesson is on your plan, and its day plan and sheets are not made yet.{' '}
          <Link href={`/next-week?week=${iso(monday)}`} className="font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>Make this week in Week Plan ›</Link>
        </p>
      </div>
    );
  } else {
    body = (
      <div>
        <h2>No lesson is planned for {isToday ? 'today' : weekday}.</h2>
        <div className={styles.buttons}>
          <Link href="/create" className="action-primary">Make something</Link>
          <Link href={`/next-week?week=${iso(monday)}`} className="action-secondary">Plan this week</Link>
        </div>
      </div>
    );
  }

  const showLesson = !failed && lesson && !isOff(day);
  const showWeek = days && !failed && !weekIsEmpty(days);
  return (
    <section aria-labelledby="today-lesson" className={styles.lesson}>
      {!showLesson && (
        <h1 id="today-lesson" className={styles.emptyTitle}>{day ? cardTitle(isToday, weekday) : 'Today’s lesson'}</h1>
      )}
      {body}
      <div className={styles.preparation}>
        {showWeek && !isOff(day) && (lesson || materials.length > 0) && (
          <section className={styles.materials}>
            <h2>Lesson materials</h2>
            {materials.length ? <MaterialCards materials={materials} art={art} /> : (
              <>
                <p className="mb-3 text-sm">Nothing is made for this lesson yet.</p>
                <MakeForLesson classId={activeClassId} dayName={weekday}
                  target={{ day: day.date, ...(lesson.plan_id ? { plan: lesson.plan_id } : {}) }} />
              </>
            )}
          </section>
        )}
        <BeforeClass materials={showWeek && !isOff(day) ? materials : []} onPrint={setPrinting} />
        {showWeek && (
          <section className={styles.week}>
            <div className={styles.weekHeading}>
              <h2>{isToday ? 'This week' : 'Next week'}</h2>
              <Link href={`/calendar?week=${days[0].date}`}>Open calendar <ChevronRight size={16} /></Link>
            </div>
            <WeekStrip days={days} todayIso={todayIso} focusIso={day?.date} />
          </section>
        )}
      </div>
      {presenting && lesson && (deck
        ? <NightLab assignmentId={deck.assignment_id} onClose={() => setPresenting(false)} />
        : <BoardView day={{ ...lesson, date: day.date }} guideId={guideId} className={activeClass?.name}
            onClose={() => setPresenting(false)} />
      )}
      {lessonOpen && lesson && (
        <LessonModal date={day.date} lesson={lesson} className={activeClass?.name} classId={activeClassId}
          onClose={() => setLessonOpen(false)} guideId={guideId} />
      )}
      {printing && (
        <PrintDialog assignmentId={printing.assignment_id} title={printing.title} defaultClassId={activeClassId}
          onClose={() => setPrinting(null)} onPrinted={load} />
      )}
    </section>
  );
}
