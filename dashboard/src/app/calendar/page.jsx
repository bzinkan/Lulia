'use client';
// The teacher's calendar (Phase 50). A Monday-to-Friday week by default: each
// school day shows the lesson from the approved Next Week plan, the materials
// made for it, the day type, and the teacher's own notes, reminders, meetings
// and events. The Month toggle shows the same days small; a day opens its week.
import GoogleIcon from '@/components/GoogleIcon';
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { useSearchParams } from 'next/navigation';
import { ChevronLeft, ChevronRight, Upload, Plus, CalendarX, Printer, Check } from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { googleRequest, loadGoogleProviders } from '@/lib/googleIntegrations';
import { useClassContext } from '@/components/ClassContext';
import { fromCalendar } from '@/lib/materialView.mjs';
import { weekNamed } from '@/lib/schoolWeek.mjs';
import { dayOf, lessonColour } from '@/lib/planAhead.mjs';
import { dayWords } from '@/lib/printShelf.mjs';
import MaterialBadge from '@/components/MaterialBadge';
import { inLessonOrder } from '@/lib/materialKinds.mjs';
import PrintDialog from '@/components/PrintDialog';
import SchoolCalendarPreviewModal from '@/components/SchoolCalendarPreviewModal';
import { ItemModal, DayTypeModal, LessonModal } from '@/components/calendar/CalendarModals';
import {
  DAY_TYPE_BY_ID, ITEM_KIND_BY_ID, materialKind, iso, fromIso, addDays, mondayOf,
  currentSchoolWeek, time12, OWN_DAY, ownLabel,
} from '@/components/calendar/calendarShared';
import { plainError } from '@/lib/plainError.mjs';

const WEEKDAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'];
const HATCH = 'repeating-linear-gradient(45deg, var(--cream), var(--cream) 7px, #F2E8D9 7px, #F2E8D9 14px)';
const LABEL = 'text-[10px] font-extrabold uppercase tracking-wider mb-1.5';

function weekLabel(monday) {
  const fri = addDays(monday, 4);
  const m = d => d.toLocaleDateString('en-US', { month: 'short' });
  const left = `${m(monday)} ${monday.getDate()}`;
  const right = monday.getMonth() === fri.getMonth() ? `${fri.getDate()}` : `${m(fri)} ${fri.getDate()}`;
  return `${left} – ${right}, ${fri.getFullYear()}`;
}

function DayTypeChip({ school, ownDay, onClick }) {
  const t = school && school.day_type !== 'school_day' ? DAY_TYPE_BY_ID[school.day_type] : null;
  if (!t && ownDay) {
    return (
      <button onClick={onClick} title="Lulia plans no lesson or sheet for this class on this day. Change it here."
        className="self-start text-left text-[10px] font-extrabold px-2 py-[3px] rounded-full"
        style={{ color: OWN_DAY.color, background: 'white', border: `1px solid ${OWN_DAY.color}`, cursor: 'pointer' }}>
        {ownLabel(ownDay)}
      </button>
    );
  }
  if (!t) {
    return (
      <button onClick={onClick} title="Mark this day as no school, a holiday, a half day, a PD day or a break"
        className="cal-quiet self-start flex items-center gap-1 text-[11px] font-bold px-2 py-[3px] rounded-full"
        style={{ color: 'var(--text-mid)', background: 'white', border: '1px solid var(--border)', cursor: 'pointer' }}>
        <CalendarX className="w-3 h-3" /> Mark no school
      </button>
    );
  }
  return (
    <button onClick={onClick} title="Change the day type"
      className="self-start text-left text-[10px] font-extrabold px-2 py-[3px] rounded-full"
      style={{ color: t.color, background: 'white', border: `1px solid ${t.color}`, cursor: 'pointer' }}>
      {t.label}{school.label ? ` · ${school.label}` : ''}
    </button>
  );
}

function LessonCard({ lesson, onOpen }) {
  const steps = lesson.procedures.slice(0, 3);
  const more = lesson.procedures.length - steps.length;
  return (
    <button onClick={onOpen} className="cal-lesson w-full text-left rounded-xl px-2.5 py-2"
      style={{ background: 'white', border: '1px solid var(--border)', borderLeft: '4px solid var(--sage)', cursor: 'pointer' }}>
      <div className="font-serif text-[15px] leading-tight mb-1" style={{ color: 'var(--text-dark)' }}>{lesson.title}</div>
      {lesson.objective && (
        <p className="text-[12px] leading-snug mb-1.5" style={{ color: 'var(--text-mid)' }}>{lesson.objective}</p>
      )}
      {steps.map((p, i) => (
        <div key={i} className="flex gap-1.5 text-[11px] leading-[1.5]" style={{ color: 'var(--text-mid)' }}>
          <b className="font-bold whitespace-nowrap min-w-[40px]" style={{ color: 'var(--text-light)' }}>
            {p.duration_minutes ? `${p.duration_minutes} min` : '·'}
          </b>
          <span className="min-w-0 break-words">{p.phase}</span>
        </div>
      ))}
      {(lesson.practice || []).map((line, i) => (
        <p key={`p${i}`} className="text-[11px] leading-snug mt-1 font-semibold" style={{ color: 'var(--text-mid)' }}>
          Practice on {line.site_name}: {line.what}
        </p>
      ))}
      {lesson.standards.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-1.5">
          {lesson.standards.slice(0, 3).map(c => (
            <span key={c} className="text-[9px] font-bold px-1.5 py-px rounded-md max-w-full truncate"
              style={{ background: 'rgba(107,160,138,0.14)', color: '#4D7D69' }}>{c}</span>
          ))}
        </div>
      )}
      <div className="text-[11px] font-bold mt-1.5" style={{ color: 'var(--coral)' }}>
        Whole lesson{more > 0 ? ` (${more} more step${more === 1 ? '' : 's'})` : ''} ›
      </div>
    </button>
  );
}

// A sheet a student hands in prints from its day (Phase 153): its name opens it, Print opens the same window every
// print uses, and the line under the name says once it has been printed for this class.
function PrintableRow({ m, week, onPrint }) {
  const { environment } = useClassContext();
  const [kind, , label] = materialKind(m.output_template_id, m.delivery, m.job, environment);
  const printed = !!m.printed_at;
  return (
    <div className="cal-row rounded-[10px] px-2 py-1.5 mb-1.5" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <Link href={`/assignments/${m.assignment_id}${fromCalendar(week)}`} title={`${label}: ${m.title || ''}`}
        className="flex items-center gap-2 min-w-0" style={{ color: 'var(--text-dark)' }}>
        <MaterialBadge kind={kind} size={22} />
        <span className="min-w-0 flex-1 text-[12px] font-bold truncate hover:underline">{m.title || label}</span>
      </Link>
      {/* A day column is narrow beside Lulia's panel, so the line holds one thing: the kind, or that it is printed. */}
      <div className="flex items-center justify-between gap-2 mt-1">
        {printed ? (
          <span className="flex-shrink-0 inline-flex items-center gap-0.5 text-[10px] font-bold" style={{ color: 'var(--green-text)' }}
            title={`${label}, printed ${dayWords(m.printed_at)}`}>
            <Check className="w-3 h-3" aria-hidden="true" /> Printed
          </span>
        ) : (
          <span className="min-w-0 truncate text-[10px] font-semibold" style={{ color: 'var(--text-light)' }}>{label}</span>
        )}
        <button type="button" onClick={() => onPrint(m)} aria-label={`Print ${label}: ${m.title || ''}`}
          title={printed ? `Printed ${dayWords(m.printed_at)}. Print it again` : 'Print it for the class'}
          className="cal-print flex-shrink-0 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-bold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: printed ? 'var(--text-mid)' : 'var(--coral)', cursor: 'pointer' }}>
          <Printer className="w-3 h-3" aria-hidden="true" /> Print
        </button>
      </div>
    </div>
  );
}

function MaterialRow({ m, week, onPrint }) {
  const { environment } = useClassContext();
  const [kind, , label] = materialKind(m.output_template_id, m.delivery, m.job, environment);
  if (m.printable && onPrint) return <PrintableRow m={m} week={week} onPrint={onPrint} />;
  return (
    <Link href={`/assignments/${m.assignment_id}${fromCalendar(week)}`} title={`${label}: ${m.title || ''}`}
      className="cal-row flex items-center gap-2 rounded-[10px] px-2 py-1.5 mb-1.5"
      style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
      <MaterialBadge kind={kind} size={22} />
      <span className="min-w-0 flex-1">
        <span className="block text-[12px] font-bold truncate">{m.title || label}</span>
        <span className="block text-[10px] font-semibold" style={{ color: 'var(--text-light)' }}>{label}</span>
      </span>
      <ChevronRight className="w-3.5 h-3.5 flex-shrink-0" style={{ color: 'var(--text-light)' }} />
    </Link>
  );
}

function OwnItem({ item, onClick }) {
  const when = item.start_time
    ? `${time12(item.start_time)}${item.end_time ? ` – ${time12(item.end_time)}` : ''}` : '';
  if (item.kind === 'note') {
    return (
      <button onClick={onClick} className="block w-full text-left rounded-[10px] px-2.5 py-1.5 mb-1.5"
        style={{
          background: '#FFF5C4', border: '1px solid #E9D27A', color: 'var(--text-dark)', cursor: 'pointer',
          fontFamily: "'Caveat', cursive, sans-serif", fontSize: 17, lineHeight: 1.2, transform: 'rotate(-0.6deg)',
        }}>
        {when && <span className="block text-[10px] font-extrabold" style={{ fontFamily: 'Nunito, sans-serif', color: '#9C7A1F' }}>{when}</span>}
        <span className="break-words">{item.title}</span>
      </button>
    );
  }
  const k = ITEM_KIND_BY_ID[item.kind] || ITEM_KIND_BY_ID.event;
  return (
    <button onClick={onClick} className="cal-row block w-full text-left rounded-[10px] px-2 py-1.5 mb-1.5 text-[12px] leading-snug"
      style={{ background: 'white', border: '1px solid var(--border)', borderLeft: `4px solid ${k.color}`, color: 'var(--text-dark)', cursor: 'pointer' }}>
      <span className="block text-[10px] font-extrabold" style={{ color: k.color }}>
        {when || k.label}
      </span>
      <span className="break-words font-semibold">{item.title}</span>
      {item.details && <span className="block text-[11px] break-words" style={{ color: 'var(--text-mid)' }}>{item.details}</span>}
    </button>
  );
}

function DayColumn({ day, isToday, onAdd, onEditItem, onDayType, onLesson, onPrint, onGiveBack }) {
  const d = fromIso(day.date);
  const off = day.school && !day.school.is_school_day;
  const own = !off && day.own_day;
  return (
    <section aria-label={d.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}
      aria-current={isToday ? 'date' : undefined}
      className="fn-calendar-day flex flex-col gap-2.5 rounded-[18px] p-3 md:min-h-[430px] min-w-0"
      style={{ background: off ? HATCH : 'var(--warm-card)', border: isToday ? '2px solid var(--coral)' : '1px solid var(--border)' }}>
      <div className="flex items-baseline justify-between">
        <span className="text-[11px] font-extrabold uppercase tracking-wider"
          style={{ color: isToday ? 'var(--coral)' : 'var(--text-light)' }}>
          {d.toLocaleDateString('en-US', { weekday: 'short' })}{isToday ? ' · today' : ''}
        </span>
        <span className="font-serif text-[24px] leading-none" style={{ color: isToday ? 'var(--coral)' : 'var(--text-dark)' }}>
          {d.getDate()}
        </span>
      </div>
      <DayTypeChip school={day.school} ownDay={day.own_day} onClick={onDayType} />

      {off ? (
        <div className="font-serif text-[18px] text-center my-4" style={{ color: 'var(--text-mid)' }}>No school</div>
      ) : own && !day.lesson ? (
        // A day the class keeps for the teacher's own plans (Phase 169): Lulia plans nothing here.
        <div className="rounded-xl px-2.5 py-2" style={{ background: 'white', border: `1px solid ${OWN_DAY.color}` }}>
          <span className="block font-serif text-[15px] leading-tight" style={{ color: 'var(--text-dark)' }}>{ownLabel(day.own_day)}</span>
          <span className="block text-[11.5px] mt-1" style={{ color: 'var(--text-mid)' }}>
            Yours. Lulia plans no lesson or sheet for this class today.
          </span>
          {day.date >= iso(new Date()) && (
            <button type="button" onClick={onGiveBack} className="mt-1 text-[11.5px] font-bold underline" style={{ color: OWN_DAY.color }}>
              Give it back to Lulia
            </button>
          )}
        </div>
      ) : (
        <div>
          <div className={LABEL} style={{ color: 'var(--text-light)' }}>Lesson</div>
          {day.lesson ? <LessonCard lesson={day.lesson} onOpen={onLesson} /> : day.planned ? (
            // The class's plan puts a lesson here; its day plan and sheets are made with its week (Phase 145).
            <Link href={`/next-week?week=${iso(mondayOf(d))}`} className="cal-lesson block rounded-xl px-2.5 py-2"
              style={{ background: 'white', border: '1px dashed var(--border)', borderTop: `4px solid ${lessonColour(day.planned.lesson_id)}` }}>
              <span className="block font-serif text-[15px] leading-tight" style={{ color: 'var(--text-dark)' }}>{day.planned.title}</span>
              {day.planned.of > 1 && (
                <span className="block text-[12px] font-bold mt-0.5" style={{ color: lessonColour(day.planned.lesson_id) }}>{dayOf(day.planned)}</span>
              )}
              <span className="block text-[11.5px] mt-1" style={{ color: 'var(--text-mid)' }}>Planned, not made yet. Open it in Week Plan ›</span>
            </Link>
          ) : (
            <p className="text-[12px] italic" style={{ color: 'var(--text-light)' }}>
              No lesson planned.{' '}
              {/* It names the day's week: a bare link opens the week Next Week is planning, whatever week is on screen. */}
              <Link href={`/next-week?week=${iso(mondayOf(d))}`} className="not-italic font-bold" style={{ color: 'var(--coral)' }}>Plan it in Week Plan ›</Link>
            </p>
          )}
        </div>
      )}

      {(!off || day.materials.length > 0) && (
        <div>
          <div className={LABEL} style={{ color: 'var(--text-light)' }}>Materials</div>
          {day.materials.length === 0
            ? <p className="text-[12px] italic" style={{ color: 'var(--text-light)' }}>Nothing made for this day.</p>
            : inLessonOrder(day.materials).map(m => <MaterialRow key={m.assignment_id} m={m} week={iso(mondayOf(d))} onPrint={onPrint} />)}
        </div>
      )}

      {day.items.length > 0 && (
        <div>
          <div className={LABEL} style={{ color: 'var(--text-light)' }}>Mine</div>
          {day.items.map(it => <OwnItem key={it.item_id} item={it} onClick={() => onEditItem(it)} />)}
        </div>
      )}

      {(day.classroom || []).length > 0 && (
        <div>
          <div className={`${LABEL} flex items-center gap-1`} style={{ color: 'var(--text-light)' }}>
            <GoogleIcon product="classroom" size={16} /> Due in Classroom
          </div>
          {day.classroom.map((work, i) => (
            <a key={`${work.title}-${i}`} href={work.url || undefined} target="_blank" rel="noreferrer"
              className="cal-row block rounded-[10px] px-2 py-1.5 mb-1.5 text-[12px] leading-snug"
              style={{ background: 'white', border: '1px solid var(--border)', borderLeft: '4px solid #25A667', color: 'var(--text-dark)' }}>
              <span className="block text-[10px] font-extrabold" style={{ color: '#1E7F4F' }}>{work.course}</span>
              <span className="break-words font-semibold">{work.title}</span>
            </a>
          ))}
        </div>
      )}

      <button onClick={onAdd}
        className="cal-add mt-auto flex items-center justify-center gap-1 rounded-[10px] py-1.5 text-[12px] font-bold"
        style={{ background: 'none', border: '1px dashed var(--border)', color: 'var(--text-light)', cursor: 'pointer' }}>
        <Plus className="w-3.5 h-3.5" /> Add
      </button>
    </section>
  );
}

function MonthCell({ day, inMonth, isToday, onOpen }) {
  const d = fromIso(day.date);
  const off = day.school && !day.school.is_school_day;
  const t = day.school && day.school.day_type !== 'school_day' ? DAY_TYPE_BY_ID[day.school.day_type] : null;
  const own = !off && day.own_day;
  const counts = [
    day.materials.length ? `${day.materials.length} made` : null,
    day.items.length ? `${day.items.length} mine` : null,
    (day.classroom || []).length ? `${day.classroom.length} due in Classroom` : null,
  ].filter(Boolean).join(' · ');
  return (
    <button onClick={onOpen} title="Open this week" aria-current={isToday ? 'date' : undefined}
      className="fn-calendar-monthday cal-row min-h-[92px] p-1.5 text-left rounded-[10px] min-w-0 flex flex-col"
      style={{
        background: off ? HATCH : 'var(--warm-card)', opacity: inMonth ? 1 : 0.5, cursor: 'pointer',
        border: isToday ? '2px solid var(--coral)' : '1px solid var(--border)',
      }}>
      <div className="flex items-center gap-1.5 min-w-0">
        <b className="text-[12px]" style={{ color: isToday ? 'var(--coral)' : 'var(--text-dark)' }}>{d.getDate()}</b>
        {t && <span className="text-[9px] font-extrabold truncate" style={{ color: t.color }}>{t.label}</span>}
        {!t && own && <span className="text-[9px] font-extrabold truncate" style={{ color: OWN_DAY.color }}>{ownLabel(day.own_day)}</span>}
      </div>
      {day.lesson && !off && (
        <div className="text-[10px] font-bold leading-tight mt-1 line-clamp-2" style={{ color: 'var(--text-dark)' }}>
          {day.lesson.title}
        </div>
      )}
      {!day.lesson && day.planned && !off && (
        // A lesson of the class's plan runs across its days as one colour; its name opens it and each Monday.
        <div className="mt-1 -mx-1.5 min-w-0">
          <div className="px-1.5 py-0.5 text-[10px] font-bold leading-tight min-h-[14px]"
            style={{ background: lessonColour(day.planned.lesson_id), color: 'white' }}>
            <span className="line-clamp-2">{day.planned.number === 1 || day.weekday === 'mon' ? day.planned.title : ''}</span>
          </div>
          {day.planned.of > 1 && (
            <div className="px-1.5 text-[9px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{dayOf(day.planned)}</div>
          )}
        </div>
      )}
      <div className="flex flex-wrap gap-[3px] mt-1">
        {day.materials.map(m => <i key={m.assignment_id} className="w-[7px] h-[7px] rounded-full" style={{ background: materialKind(m.output_template_id, m.delivery, m.job)[1] }} />)}
        {day.items.map(it => <i key={it.item_id} className="w-[7px] h-[7px] rounded-full" style={{ background: (ITEM_KIND_BY_ID[it.kind] || ITEM_KIND_BY_ID.event).color }} />)}
        {(day.classroom || []).map((work, i) => <i key={`c${i}`} className="w-[7px] h-[7px] rounded-full" style={{ background: '#25A667' }} />)}
      </div>
      {counts && <div className="text-[9px] mt-auto pt-0.5" style={{ color: 'var(--text-light)' }}>{counts}</div>}
    </button>
  );
}

// The week that stands for a month in the address: the one with its 15th, which is always inside it.
const midMonth = d => mondayOf(new Date(d.getFullYear(), d.getMonth(), 15));

export default function CalendarPage() {
  return <Suspense fallback={null}><TeacherCalendar /></Suspense>;
}

function TeacherCalendar() {
  const { activeClassId, classes, teacherId } = useClassContext();
  const activeClass = classes.find(c => c.class_id === activeClassId);

  // The address keeps the week and the view, so a sheet's back link and another class's Calendar open on the same days.
  const params = useSearchParams();
  const [view, setView] = useState(() => (params.get('view') === 'month' ? 'month' : 'week'));
  const [monday, setMonday] = useState(() => weekNamed(params.get('week')) || currentSchoolWeek());   // week view anchor
  const [month, setMonth] = useState(() => { const t = weekNamed(params.get('week')) || new Date(); return new Date(t.getFullYear(), t.getMonth(), 1); });
  const [days, setDays] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [modal, setModal] = useState(null);       // {type: 'item'|'day'|'lesson', day, item?}
  const [printing, setPrinting] = useState(null); // the sheet whose Print window is open
  const [uploading, setUploading] = useState(false);
  const [parsedCalendar, setParsedCalendar] = useState(null);
  const calUploadRef = useRef(null);
  const todayIso = iso(new Date());

  // The range on screen: one school week, or every school week touching the month.
  const [rangeStart, rangeEnd] = useMemo(() => {
    if (view === 'week') return [monday, addDays(monday, 4)];
    const last = new Date(month.getFullYear(), month.getMonth() + 1, 0);
    return [mondayOf(month), addDays(mondayOf(last), 4)];
  }, [view, monday, month]);
  const startIso = iso(rangeStart), endIso = iso(rangeEnd);

  const load = useCallback(async () => {
    if (!teacherId) return;
    setLoading(true); setError(null);
    try {
      const cls = activeClassId ? `&class_id=${activeClassId}` : '';
      const data = await apiFetch(`/api/v1/teacher-calendar/days?start=${startIso}&end=${endIso}${cls}`);
      setDays(data.days.filter(d => d.weekday !== 'sat' && d.weekday !== 'sun'));
    } catch (e) {
      setError('The calendar could not be loaded. Try again in a moment.');
    } finally {
      setLoading(false);
    }
  }, [teacherId, activeClassId, startIso, endIso]);

  useEffect(() => { load(); }, [load]);

  // A day the class kept for the teacher's own plans goes back to Lulia's plan (Phase 169).
  async function giveBack(day) {
    if (!activeClassId) return;
    try {
      await apiFetch('/api/v1/own-days', {
        method: 'PUT', body: JSON.stringify({ class_id: activeClassId, dates: [day.date], own: false, today: todayIso }),
      });
      load();
    } catch (e) {
      setError(plainError(e, 'That day could not be given back. Try again in a moment.'));
    }
  }

  const shownIso = iso(view === 'week' ? monday : midMonth(month));
  useEffect(() => {
    const url = new URL(window.location.href);
    if (view === 'month') url.searchParams.set('view', 'month'); else url.searchParams.delete('view');
    if (shownIso === iso(view === 'week' ? currentSchoolWeek() : midMonth(new Date()))) url.searchParams.delete('week');
    else url.searchParams.set('week', shownIso);
    if (url.href !== window.location.href) window.history.replaceState(null, '', url);
  }, [view, shownIso]);

  // Days off Lulia read from a school calendar in Drive, offered here where they go (Phase 79).
  const [driveCalendars, setDriveCalendars] = useState([]);
  const [openedCalendar, setOpenedCalendar] = useState(null);
  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => {
      if (!providers.drive?.enabled || !providers.drive?.connected) return null;
      return googleRequest('/recommendations');
    }).then((result) => {
      if (live && result) setDriveCalendars((result.recommendations || []).filter((r) => r.kind === 'calendar'));
    }).catch(() => {});
    return () => { live = false; };
  }, []);

  async function openDriveCalendar(rec) {
    try {
      setParsedCalendar(await googleRequest('/sources/' + encodeURIComponent(rec.source_id) + '/calendar'));
      setOpenedCalendar(rec);
    } catch {
      setError('Lulia could not open the days off from that Drive calendar. Try Refresh now in Settings.');
    }
  }

  async function dropDriveCalendar(rec) {
    await googleRequest('/recommendations/' + encodeURIComponent(rec.id), { method: 'DELETE' }).catch(() => {});
    setDriveCalendars((current) => current.filter((item) => item.id !== rec.id));
  }

  function calendarSaved() {
    load();
    if (openedCalendar) dropDriveCalendar(openedCalendar);
    setOpenedCalendar(null);
  }

  // From a Drive school calendar's card: review the days off Lulia read from it (Phase 74).
  useEffect(() => {
    const url = new URL(window.location.href);
    const sourceId = url.searchParams.get('drive_calendar');
    if (!sourceId) return;
    url.searchParams.delete('drive_calendar');
    window.history.replaceState(window.history.state, '', url);
    googleRequest('/sources/' + encodeURIComponent(sourceId) + '/calendar')
      .then(setParsedCalendar)
      .catch(() => setError('Lulia could not open the days off from that Drive calendar. Try Refresh now in Settings.'));
  }, []);

  function shift(dir) {
    if (view === 'week') setMonday(addDays(monday, 7 * dir));
    else setMonth(new Date(month.getFullYear(), month.getMonth() + dir, 1));
  }
  function goToday() {
    const t = new Date();
    setMonday(currentSchoolWeek(t));
    setMonth(new Date(t.getFullYear(), t.getMonth(), 1));
  }
  function switchView(next) {
    if (next === view) return;
    if (next === 'month') setMonth(new Date(monday.getFullYear(), monday.getMonth(), 1));
    setDays(null);
    setView(next);
  }
  function openWeekOf(dateIso) {
    setMonday(mondayOf(fromIso(dateIso)));
    setDays(null);
    setView('week');
  }

  async function handleCalendarUpload(file) {
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    try {
      setParsedCalendar(await apiUpload('/api/v1/upload/school-calendar/parse', formData));
    } catch (e) {
      setError('That file could not be read as a school calendar.');
    } finally {
      setUploading(false);
    }
  }

  const rangeLabel = view === 'week'
    ? weekLabel(monday)
    : month.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  const shown = days && days.length && days[0].date === startIso ? days : null;
  const navBtn = { color: 'var(--text-mid)', background: 'var(--cream)', border: '1px solid var(--border)', cursor: 'pointer' };

  return (
    <div className="fn-calendar max-w-[1280px] mx-auto">
      <style>{`
        .cal-row, .cal-lesson, .cal-add, .cal-quiet { transition: border-color .15s, box-shadow .15s, color .15s; }
        .cal-row:hover, .cal-lesson:hover { box-shadow: 0 2px 10px var(--shadow); }
        .cal-add:hover, .cal-quiet:hover, .cal-print:hover { color: var(--coral) !important; border-color: var(--coral) !important; }
        .cal-row:focus-visible, .cal-lesson:focus-visible, .cal-add:focus-visible, .cal-quiet:focus-visible, .cal-print:focus-visible { outline: 2px solid var(--coral); outline-offset: 2px; }
      `}</style>

      {/* Header */}
      <div className="fn-work-heading flex items-center justify-between mb-4 flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-[12px] flex items-center justify-center"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
            <Image src="/icons/calendar.png" alt="" width={32} height={32} />
          </div>
          <div>
            <h1 className="font-serif text-[26px] leading-tight" style={{ color: 'var(--text-dark)' }}>Calendar</h1>
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              {activeClass ? `${activeClass.name} · ` : ''}{view === 'week' ? `Week of ${rangeLabel}` : rangeLabel}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button onClick={() => setModal({ type: 'daysoff' })}
            title="Mark a day or a break as no school, a holiday, a half day or a PD day"
            className="flex items-center gap-2 px-3 py-2 rounded-xl text-[12px] font-bold action-primary"
            style={{ border: 'none', cursor: 'pointer' }}>
            <CalendarX className="w-3.5 h-3.5" /> Mark days off
          </button>
          <input type="file" ref={calUploadRef} accept=".pdf,.docx,.csv,.txt" className="hidden"
            onChange={e => { if (e.target.files[0]) handleCalendarUpload(e.target.files[0]); e.target.value = ''; }} />
          <button onClick={() => calUploadRef.current?.click()} disabled={uploading}
            title="Upload your school's yearly calendar (PDF, DOCX, CSV or TXT). Lulia marks the holidays, breaks, PD days and half days, and Week Plan skips the days off."
            className="flex items-center gap-2 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50"
            style={{ background: 'var(--cream)', color: 'var(--coral)', border: '1px solid var(--border)', cursor: 'pointer' }}>
            <Upload className="w-3.5 h-3.5" /> {uploading ? 'Reading…' : 'Upload school calendar'}
          </button>
        </div>
      </div>

      {/* Range bar */}
      <div className="fn-cal-tools rounded-card px-3 py-2.5 mb-3.5 flex items-center gap-2 flex-wrap"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <button onClick={() => shift(-1)} className="p-1.5 rounded-lg" style={navBtn}
          aria-label={view === 'week' ? 'Previous week' : 'Previous month'}>
          <ChevronLeft className="w-4 h-4" />
        </button>
        <span className="text-[15px] font-bold min-w-[170px] text-center" style={{ color: 'var(--text-dark)' }}>{rangeLabel}</span>
        <button onClick={() => shift(1)} className="p-1.5 rounded-lg" style={navBtn}
          aria-label={view === 'week' ? 'Next week' : 'Next month'}>
          <ChevronRight className="w-4 h-4" />
        </button>
        <button onClick={goToday} className="ml-1 px-2.5 py-1.5 rounded-lg text-[12px] font-bold"
          style={{ ...navBtn, color: 'var(--coral)' }}>
          {view === 'week' ? 'This week' : 'This month'}
        </button>
        {loading && <span className="text-[11px]" style={{ color: 'var(--text-light)' }}>Loading…</span>}
        {/* The week on screen, where it is planned and changed (Phase 167). */}
        {view === 'week' && activeClassId && (
          <Link href={`/next-week?week=${startIso}`} className="text-[12px] font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
            Plan or change this week in Week Plan ›
          </Link>
        )}
        <div className="ml-auto flex p-[3px] rounded-xl" role="group" aria-label="View"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
          {['week', 'month'].map(v => (
            <button key={v} onClick={() => switchView(v)} aria-pressed={view === v}
              className="px-3.5 py-1.5 rounded-[9px] text-[12px] font-bold"
              style={{
                background: view === v ? 'var(--coral)' : 'transparent', border: 'none', cursor: 'pointer',
                color: view === v ? 'white' : 'var(--text-mid)',
              }}>
              {v === 'week' ? 'Week' : 'Month'}
            </button>
          ))}
        </div>
      </div>

      {driveCalendars.map((rec) => (
        <div key={rec.id} className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl px-4 py-3 text-[13px]"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
          <div className="min-w-0">
            <p className="flex items-center gap-2 font-bold"><GoogleIcon product="drive" /> {rec.title}</p>
            <p style={{ color: 'var(--text-mid)' }}>{rec.detail}</p>
          </div>
          <div className="flex items-center gap-3">
            <button type="button" className="action-primary rounded-xl px-3 py-2 font-bold" onClick={() => openDriveCalendar(rec)}>Review days off</button>
            <button type="button" className="underline" style={{ color: 'var(--text-mid)' }} onClick={() => dropDriveCalendar(rec)}>Not needed</button>
          </div>
        </div>
      ))}

      {error && (
        <div className="mb-3 p-3 rounded-xl text-[13px]"
          style={{ background: 'rgba(239,68,68,0.08)', border: '1px solid #EF4444', color: '#B91C1C' }}>
          {error}
        </div>
      )}

      {!shown ? (
        !error && (
          <div className="fn-week-columns grid grid-cols-1 md:grid-cols-5 gap-2.5">
            {WEEKDAY_NAMES.map(n => (
              <div key={n} className="rounded-[18px] h-[220px] animate-pulse" style={{ background: 'var(--border)', opacity: 0.35 }} />
            ))}
          </div>
        )
      ) : view === 'week' ? (
        <div className="fn-week-columns grid grid-cols-1 md:grid-cols-5 gap-2.5">
          {shown.map(day => (
            <DayColumn key={day.date} day={day} isToday={day.date === todayIso}
              onAdd={() => setModal({ type: 'item', day })}
              onEditItem={item => setModal({ type: 'item', day, item })}
              onDayType={() => setModal({ type: 'day', day })}
              onLesson={() => setModal({ type: 'lesson', day })}
              onPrint={setPrinting}
              onGiveBack={() => giveBack(day)} />
          ))}
        </div>
      ) : (
        <div className="rounded-[18px] p-2" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="grid grid-cols-5 gap-1">
            {WEEKDAY_NAMES.map(n => (
              <div key={n} className="text-center text-[10px] uppercase tracking-wider font-extrabold py-1"
                style={{ color: 'var(--text-light)' }}>{n}</div>
            ))}
            {shown.map(day => (
              <MonthCell key={day.date} day={day} isToday={day.date === todayIso}
                inMonth={fromIso(day.date).getMonth() === month.getMonth()}
                onOpen={() => openWeekOf(day.date)} />
            ))}
          </div>
        </div>
      )}

      {/* Legend */}
      <div className="flex flex-wrap gap-x-4 gap-y-1 mt-3 text-[11px]" style={{ color: 'var(--text-mid)' }}>
        {[['var(--sage)', 'Lesson from your Week Plan'], ['#D86C52', 'Reminder'], ['#4E8C96', 'Meeting'],
          ['#8C5A82', 'Event'], ['#E9C93F', 'Note']].map(([c, l]) => (
          <span key={l} className="flex items-center gap-1.5">
            <i className="inline-block w-[9px] h-[9px] rounded-[3px]" style={{ background: c }} />{l}
          </span>
        ))}
      </div>

      {modal?.type === 'item' && (
        <ItemModal date={modal.day.date} item={modal.item} onDone={load} onClose={() => setModal(null)} />
      )}
      {modal?.type === 'day' && (
        <DayTypeModal date={modal.day.date} school={modal.day.school} onDone={load} onClose={() => setModal(null)}
          classId={activeClassId} className={activeClass?.name} ownDay={modal.day.own_day} />
      )}
      {modal?.type === 'daysoff' && (
        <DayTypeModal pickDates onDone={load} onClose={() => setModal(null)} classId={activeClassId} className={activeClass?.name}
          date={view === 'week' ? (startIso <= todayIso && todayIso <= endIso ? todayIso : startIso)
            : (month.getMonth() === new Date().getMonth() && month.getFullYear() === new Date().getFullYear() ? todayIso : iso(month))} />
      )}
      {modal?.type === 'lesson' && modal.day.lesson && (
        <LessonModal date={modal.day.date} lesson={modal.day.lesson} className={activeClass?.name} classId={activeClassId} onClose={() => setModal(null)}
          guideId={modal.day.materials.find(m => m.output_template_id === 'teacher_guide')?.assignment_id || null} />
      )}
      {printing && (
        <PrintDialog assignmentId={printing.assignment_id} title={printing.title} defaultClassId={activeClassId}
          onClose={() => setPrinting(null)} onPrinted={load} />
      )}
      {parsedCalendar && (
        <SchoolCalendarPreviewModal parsed={parsedCalendar} teacherId={teacherId}
          onSaved={calendarSaved} onClose={() => { setParsedCalendar(null); setOpenedCalendar(null); }} />
      )}
    </div>
  );
}
