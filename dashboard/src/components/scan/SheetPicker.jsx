'use client';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Printer, Search } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { chipLabel, lessonLine, localDay, matches, sections } from '@/lib/printShelf.mjs';

// The sheets a class can print, one line a lesson (Phase 135). Each sheet appears once, at its newest version,
// with the day it is for and what has happened to it in this class. A chip prints that piece.

const EARLIER_SHOWN = 5;

function errorText(err) {
  const text = String(err?.message || err || '');
  const match = text.match(/\{.*\}$/s);
  if (match) {
    try {
      const body = JSON.parse(match[0]);
      return body.error || body.detail || text;
    } catch { /* fall through */ }
  }
  return text;
}

function Lesson({ lesson, roster, onPrint }) {
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5">
      <div className="flex-1 min-w-[220px]">
        <p className="text-[14px] font-semibold leading-snug" style={{ color: 'var(--text-dark)' }}>{lesson.title}</p>
        <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>{lessonLine(lesson, roster)}</p>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {lesson.sheets.map((sheet) => (
          <button
            key={sheet.assignment_id} type="button" onClick={() => onPrint(sheet)}
            title={sheet.versions > 1 ? `Print ${sheet.title} (newest of ${sheet.versions} versions)` : `Print ${sheet.title}`}
            className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[12.5px] font-bold"
            style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
          >
            <Printer className="w-3.5 h-3.5" style={{ color: 'var(--coral)' }} aria-hidden="true" />
            {chipLabel(sheet, lesson)}
          </button>
        ))}
      </div>
    </li>
  );
}

export default function SheetPicker({ classId, onPrint, reload = 0, extra = null }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState('');
  const [allEarlier, setAllEarlier] = useState(false);

  const load = useCallback(() => {
    if (!classId) return;
    setError(null);
    apiFetch(`/api/v1/class-folders/${encodeURIComponent(classId)}/printable`)
      .then(setData)
      .catch((e) => setError(errorText(e)));
  }, [classId]);
  useEffect(() => { setData(null); load(); }, [load, reload]);

  const groups = useMemo(() => {
    const lessons = (data?.lessons || []).filter((l) => matches(l, query));
    // A sheet just uploaded for another class is not in this one's list; it stays in reach here.
    const listed = new Set((data?.lessons || []).flatMap((l) => l.sheets.map((s) => s.assignment_id)));
    const added = extra && !listed.has(extra.assignment_id)
      ? [{ title: 'Just uploaded', lessons: [{ title: extra.title, day: null, made: localDay(), sheets: [{ ...extra, kind: 'own_sheet', label: 'Your sheet', papers: 0, approved: 0, versions: 1 }] }] }]
      : [];
    return [...added, ...sections(lessons, localDay())];
  }, [data, query, extra]);

  if (!classId) return <p className="text-sm" style={{ color: 'var(--text-mid)' }}>Open a class to see the sheets you can print for it.</p>;
  if (error) return <p className="text-sm" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <p className="text-sm" style={{ color: 'var(--text-light)' }}>Loading your sheets…</p>;
  if (!data.lessons.length && !extra) return <p className="text-sm" style={{ color: 'var(--text-mid)' }}>No sheets in this class yet. Make one on Create.</p>;

  const found = groups.reduce((n, g) => n + g.lessons.length, 0);
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 rounded-xl px-3 py-2" style={{ border: '1px solid var(--border)', background: 'white' }}>
        <Search className="w-4 h-4 shrink-0" style={{ color: 'var(--text-light)' }} aria-hidden="true" />
        <span className="sr-only">Find a sheet</span>
        <input
          type="search" value={query} onChange={(e) => setQuery(e.target.value)}
          placeholder="Find a sheet: subtracting, exit ticket, Tuesday, not printed"
          className="flex-1 min-w-0 text-sm outline-none bg-transparent" style={{ color: 'var(--text-dark)' }}
        />
      </label>
      {!found && <p className="text-sm" style={{ color: 'var(--text-mid)' }}>No sheet matches &ldquo;{query}&rdquo;.</p>}
      {groups.map((group) => {
        const cut = group.title === 'Earlier' && !allEarlier && !query && group.lessons.length > EARLIER_SHOWN + 1;
        const shown = cut ? group.lessons.slice(0, EARLIER_SHOWN) : group.lessons;
        return (
          <section key={group.title} aria-label={group.title}>
            <h3 className="text-[12px] font-bold uppercase tracking-wide mb-1" style={{ color: 'var(--text-light)' }}>{group.title}</h3>
            <ul className="rounded-xl overflow-hidden divide-y" style={{ border: '1px solid var(--border)', background: 'white', borderColor: 'var(--border)' }}>
              {shown.map((lesson) => (
                <Lesson key={`${lesson.day}-${lesson.title}`} lesson={lesson} roster={data.roster} onPrint={onPrint} />
              ))}
            </ul>
            {cut && (
              <button type="button" className="text-[13px] font-bold mt-1" style={{ color: 'var(--coral)' }} onClick={() => setAllEarlier(true)}>
                Show {group.lessons.length - EARLIER_SHOWN} earlier
              </button>
            )}
          </section>
        );
      })}
    </div>
  );
}
