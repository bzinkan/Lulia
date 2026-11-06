'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Sparkles } from 'lucide-react';
import { useClassContext } from '@/components/ClassContext';
import {
  TYPE_COLORS,
  TYPE_LABELS,
  TYPE_ORDER,
  getWeekMatches,
  libraryHrefForStandard,
  useWorksheetLibraryEnabled,
} from '@/lib/worksheetLibrary';

/**
 * "Ready-made this week" — library worksheets aligned to the standards of the
 * current week's plan (docs/WORKSHEET_LIBRARY_PLAN.md, Phase 2).
 *
 * Flag-gated (`worksheet_library`) and silent when there is no plan this week, so
 * it never adds an empty card to the dashboard. Each standard links to the library
 * page with that code preselected. Mounts after its fetch, so it deliberately does
 * not use the page's `.reveal` animation (those are only observed on first paint).
 */

function weekLabel(iso) {
  if (!iso) return '';
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function typeCounts(matches) {
  const counts = new Map();
  (matches || []).forEach(m => counts.set(m.activity_type, (counts.get(m.activity_type) || 0) + 1));
  return TYPE_ORDER.filter(t => counts.has(t)).map(t => [t, counts.get(t)]);
}

export default function ReadyMadeThisWeek() {
  const enabled = useWorksheetLibraryEnabled();
  const { activeClassId, loading: classesLoading } = useClassContext();
  const [data, setData] = useState(null);
  const [status, setStatus] = useState('idle'); // idle | loading | ready | error

  useEffect(() => {
    if (!enabled || classesLoading) return undefined;
    let on = true;
    setStatus('loading');
    getWeekMatches(activeClassId)
      .then(res => { if (on) { setData(res); setStatus('ready'); } })
      .catch(() => { if (on) setStatus('error'); });
    return () => { on = false; };
  }, [enabled, activeClassId, classesLoading]);

  if (!enabled || status !== 'ready' || !data?.plan) return null;

  const { plan, standards = [], total_matches: total = 0 } = data;
  const gradeLevel = plan.grade_level || '';

  return (
    <div
      className="rounded-card p-6"
      style={{
        background: 'var(--warm-card)',
        border: '1px solid var(--border)',
        boxShadow: '0 4px 16px var(--shadow)',
      }}
    >
      <div className="flex items-center justify-between mb-1">
        <h2 className="font-serif text-[20px] flex items-center gap-2" style={{ color: 'var(--text-dark)' }}>
          <Sparkles className="w-4 h-4" style={{ color: 'var(--mustard)' }} />
          Ready-made this week
        </h2>
        <Link href="/library/worksheets" className="text-[13px] font-semibold" style={{ color: 'var(--coral)' }}>
          Open library &rsaquo;
        </Link>
      </div>
      <p className="text-[12px] mb-3" style={{ color: 'var(--text-light)' }}>
        Week of {weekLabel(plan.week_start_date)}
        {plan.title ? ` · ${plan.title}` : ''}
        {' · '}
        {total === 0 ? 'no matches yet' : `${total} sheet${total === 1 ? '' : 's'} · no credits`}
      </p>

      {standards.length === 0 ? (
        <div className="py-2 text-[13px]" style={{ color: 'var(--text-light)' }}>
          No ready-made sheets for this week&apos;s standards yet.{' '}
          <Link href="/library/worksheets" className="font-semibold" style={{ color: 'var(--coral)' }}>
            Browse the library →
          </Link>
        </div>
      ) : (
        <div className="space-y-2.5">
          {standards.map(s => (
            <Link
              key={s.code}
              href={libraryHrefForStandard(s.code, { gradeLevel })}
              className="hover-lift flex items-start gap-3 p-2.5 rounded-xl"
              style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}
              title={`Open the library on ${s.short_code || s.code}`}
            >
              <span
                className="text-[11px] font-extrabold px-2 py-0.5 rounded-md shrink-0"
                style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}
              >
                {s.short_code || s.code}
              </span>
              <div className="flex-1 min-w-0">
                <div className="text-[12.5px] leading-snug line-clamp-2" style={{ color: 'var(--text-dark)' }}>
                  {s.description || s.matches?.[0]?.title}
                </div>
                <div className="flex flex-wrap gap-1 mt-1.5">
                  {typeCounts(s.matches).map(([type, n]) => (
                    <span
                      key={type}
                      className="text-[10.5px] font-extrabold uppercase tracking-wider px-1.5 py-0.5 rounded-full"
                      style={{ background: `${TYPE_COLORS[type] || 'var(--teal)'}22`, color: TYPE_COLORS[type] || 'var(--teal)' }}
                    >
                      {TYPE_LABELS[type] || type}{n > 1 ? ` ×${n}` : ''}
                    </span>
                  ))}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
