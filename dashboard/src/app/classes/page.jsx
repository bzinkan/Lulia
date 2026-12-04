'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertTriangle, CalendarDays, CheckCircle, FolderOpen, Loader2, Plus } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { gradedLine, lessonLine, nothingYet, studentsWord } from '@/lib/classCard.mjs';
import { apiError, iso, materialKind } from '@/components/calendar/calendarShared';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' };

/** One line of a class card: what it is about on the left, what it says on the right. */
function Fact({ Icon, color, label, children }) {
  return (
    <div className="flex items-start gap-2 text-[12.5px]">
      <Icon className="w-3.5 h-3.5 mt-[3px] shrink-0" style={{ color }} />
      <dt className="w-[92px] shrink-0 font-bold" style={{ color: 'var(--text-mid)' }}>{label}</dt>
      <dd className="flex-1 min-w-0" style={{ color: 'var(--text-dark)' }}>{children}</dd>
    </div>
  );
}

/** Where the class is this week and how its last graded sheet went. */
function ClassFacts({ c }) {
  if (nothingYet(c)) {
    return <p className="mt-3 text-[12.5px]" style={{ color: 'var(--text-light)' }}>Nothing made for this class yet.</p>;
  }
  const lesson = lessonLine(c.lesson);
  const graded = gradedLine(c.last_graded);
  return (
    <dl className="mt-3 space-y-1.5">
      <Fact Icon={CalendarDays} color="var(--teal)" label={lesson.label}>
        <span className="block truncate" title={lesson.none ? undefined : lesson.text} style={lesson.none ? { color: 'var(--text-light)' } : undefined}>{lesson.text}</span>
      </Fact>
      {graded && (
        <Fact Icon={CheckCircle} color="var(--sage)" label={graded.label}>
          <span className="block truncate" title={graded.title}>{graded.title}</span>
          <span className="block" style={{ color: 'var(--text-mid)' }}>
            {graded.result}
            {graded.under && <> · <b className="whitespace-nowrap" style={{ color: 'var(--amber)' }}>{graded.under}</b></>}
          </span>
        </Fact>
      )}
    </dl>
  );
}

function UnfiledRow({ sheet, classes, onFiled }) {
  const [classId, setClassId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [letter, colour, label] = materialKind(sheet.output_template_id, sheet.delivery);

  async function file(id) {
    setClassId(id);
    if (!id) return;
    setBusy(true); setError(null);
    try {
      await apiFetch(`/api/v1/class-folders/${id}/file`, { method: 'POST', body: JSON.stringify({ assignment_id: sheet.assignment_id }) });
      onFiled();
    } catch (e) { setError(apiError(e)); setBusy(false); }
  }

  return (
    <li className="flex flex-wrap items-center gap-3 px-4 py-2.5" style={{ borderTop: '1px solid var(--border)' }}>
      <span aria-hidden="true" className="w-7 h-7 rounded-lg flex items-center justify-center text-[12px] font-extrabold text-white shrink-0" style={{ background: colour }}>{letter}</span>
      <div className="flex-1 min-w-[180px]">
        <Link href={`/assignments/${sheet.assignment_id}`} className="text-[13.5px] font-semibold hover:underline" style={{ color: 'var(--text-dark)' }}>{sheet.title}</Link>
        <div className="text-[11.5px]" style={{ color: 'var(--text-light)' }}>{label} · {new Date(sheet.created_at).toLocaleDateString()}</div>
        {error && <div className="text-[12px]" style={{ color: 'var(--red)' }}>{error}</div>}
      </div>
      {busy ? <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--coral)' }} /> : (
        <select
          aria-label={`File ${sheet.title} in a class`} value={classId} onChange={(e) => file(e.target.value)}
          className="rounded-lg px-2 py-1.5 text-[12.5px] font-semibold outline-none"
          style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
        >
          <option value="">File in…</option>
          {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
        </select>
      )}
    </li>
  );
}

/** Every class as a folder, and a tray for sheets that are not in a class yet. */
export default function ClassesPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    // the teacher's own date: "today" on the server is a different day for part of every evening
    apiFetch(`/api/v1/class-folders?today=${iso(new Date())}`).then(setData).catch((e) => setError(apiError(e)));
  }, []);
  useEffect(load, [load]);

  const classes = data?.classes || [];
  const unfiled = data?.unfiled || [];

  return (
    <div className="max-w-[1100px] mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div>
          <h1 className="font-serif text-[26px]" style={{ color: 'var(--text-dark)' }}>Classes</h1>
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>Everything for a class is in its folder: sheets, slides, scans, grades and students.</p>
        </div>
        <Link href="/environments" className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)', background: 'var(--warm-card)' }}>
          <Plus className="w-4 h-4" /> Add or change classes
        </Link>
      </div>

      {error && <p className="text-[13px] mb-4" style={{ color: 'var(--red)' }}>{error}</p>}

      {data === null && !error ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2].map((i) => <div key={i} className="h-32 rounded-card animate-pulse" style={card} />)}
        </div>
      ) : classes.length === 0 ? (
        <div className="rounded-card p-12 text-center" style={card}>
          <FolderOpen className="w-12 h-12 mx-auto mb-3" style={{ color: 'var(--teal)', opacity: 0.5 }} />
          <h2 className="font-serif text-[20px] mb-1" style={{ color: 'var(--text-dark)' }}>No classes yet</h2>
          <p className="text-[13.5px] mb-4" style={{ color: 'var(--text-mid)' }}>Add your first class and it gets a folder.</p>
          <Link href="/environments" className="action-primary inline-block px-4 py-2 rounded-xl text-[13px] font-bold">Add a class</Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {classes.map((c) => (
            <Link key={c.class_id} href={`/classes/${c.class_id}`} className="hover-lift rounded-card p-5 block" style={card}>
              <div className="flex items-start gap-3">
                <span className="w-11 h-11 rounded-xl flex items-center justify-center shrink-0" style={{ background: 'var(--cream)' }}>
                  <FolderOpen className="w-6 h-6" style={{ color: 'var(--teal)' }} />
                </span>
                <div className="flex-1 min-w-0">
                  <h2 className="font-serif text-[19px] leading-tight truncate" style={{ color: 'var(--text-dark)' }}>{c.name}</h2>
                  <p className="text-[12.5px]" style={{ color: 'var(--text-light)' }}>Grade {c.grade_level} · {c.subject}{c.period ? ` · Period ${c.period}` : ''} · {studentsWord(c.students)}</p>
                </div>
                {c.waiting > 0 && (
                  <span className="text-[11px] font-bold rounded-full px-2.5 py-1 shrink-0" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>{c.waiting} to approve</span>
                )}
              </div>
              <ClassFacts c={c} />
            </Link>
          ))}
        </div>
      )}

      {classes.length > 0 && unfiled.length > 0 && (
        <section className="rounded-card mt-6 overflow-hidden" style={card}>
          <div className="px-4 py-3">
            <h2 className="font-serif text-[18px] flex items-center gap-2" style={{ color: 'var(--text-dark)' }}>
              <AlertTriangle className="w-4 h-4" style={{ color: 'var(--mustard)' }} /> Not in a class yet
            </h2>
            <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>Choose a class to file a sheet. Printing a sheet for a class files it too.</p>
          </div>
          <ul>{unfiled.map((s) => <UnfiledRow key={s.assignment_id} sheet={s} classes={classes} onFiled={load} />)}</ul>
        </section>
      )}
    </div>
  );
}
