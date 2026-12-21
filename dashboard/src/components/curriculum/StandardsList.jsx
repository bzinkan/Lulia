'use client';
// A list of standards with the teacher's taught marks, for the state and My Standards tabs of Curriculum (Phase 124).
import { useState } from 'react';
import { Check, ChevronDown, ChevronRight, Loader2, Search } from 'lucide-react';
import { coverLine, searchStandards, unitProgress } from '@/lib/standardsShelf.mjs';
import { StandardCheck } from '@/components/StandardsCoverage';
import ConflictComparison from './ConflictComparison';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function Standard({ standard, review, comparison, onOpen, onMark, marking }) {
  const cover = coverLine(standard);
  return (
    <li className="py-3 flex flex-wrap items-start gap-3" style={{ borderTop: '1px solid var(--border)' }}>
      <div className="flex-1 min-w-[min(100%,220px)]">
        {comparison && review?.code_checks?.[standard.code] === 'conflict' ? (
          <ConflictComparison code={standard.code} comparison={comparison} review={review} />
        ) : (
        <button type="button" onClick={() => onOpen(standard.code)} className="text-left rounded-lg -mx-1 px-1">
          <span className="inline-block rounded-md px-1.5 py-0.5 text-[12px] font-bold mr-2 underline underline-offset-2"
            style={{ background: standard.taught ? '#CFE5DA' : '#E6F0EC', color: 'var(--text-dark)' }}>{standard.code}</span>
          <span className="text-[13.5px]" style={{ color: 'var(--text-dark)' }}>{standard.description}</span>
          <StandardCheck review={review} code={standard.code} />
        </button>
        )}
        {cover && <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{cover}</p>}
      </div>
      <button type="button" aria-pressed={standard.taught} disabled={Boolean(marking)} onClick={() => onMark(standard.code, !standard.taught)}
        aria-label={standard.taught ? `${standard.code} is taught. Take the mark back` : `Mark ${standard.code} as taught`}
        className="shrink-0 inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-[12.5px] font-bold disabled:opacity-60"
        style={standard.taught ? { background: 'var(--sage)', color: 'white', border: '1px solid var(--sage)' } : { background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
        {marking === standard.code ? <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> : <Check className="w-3.5 h-3.5" aria-hidden="true" />}
        {standard.taught ? 'Taught' : 'Mark taught'}
      </button>
    </li>
  );
}

/** `units` is [{unit_id, name, strand, standards}]. `onOpen(code)` opens a standard; `onMark(code, taught)` is the teacher's tap. */
export default function StandardsList({ units, review, comparison, onOpen, onMark, marking }) {
  const [query, setQuery] = useState('');
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [onlyChecks, setOnlyChecks] = useState(false);
  const [toggled, setToggled] = useState({});
  const checkCount = Object.keys(review?.code_checks || {}).length;
  const needsCheck = onlyChecks && checkCount > 0;
  const filtered = query.trim().length > 0 || onlyOpen || needsCheck;
  const shown = searchStandards(units, query, { onlyOpen, checkReview: needsCheck ? review : null });
  const first = units.find((unit) => unit.standards.some((s) => !s.taught)) || units[0];
  const isOpen = (unit) => filtered || (toggled[unit.unit_id] ?? (units.length <= 3 || unit.unit_id === first?.unit_id));
  const total = shown.reduce((n, unit) => n + unit.standards.length, 0);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <label className="flex-1 min-w-[220px] flex items-center gap-2 rounded-xl px-3 py-2" style={{ background: 'white', border: '1px solid var(--border)' }}>
          <Search className="w-4 h-4 shrink-0" style={{ color: 'var(--text-mid)' }} aria-hidden="true" />
          <span className="sr-only">Find a standard</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a standard"
            className="w-full bg-transparent text-[14px] outline-none" style={{ color: 'var(--text-dark)' }} />
        </label>
        <label className="inline-flex items-center gap-2 text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
          <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} style={{ accentColor: 'var(--coral)' }} /> Not taught yet
        </label>
        {checkCount > 0 && <label className="inline-flex items-center gap-2 text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
          <input type="checkbox" checked={onlyChecks} onChange={(e) => setOnlyChecks(e.target.checked)} style={{ accentColor: 'var(--coral)' }} /> Needs review ({checkCount})
        </label>}
      </div>
      {filtered && <p role="status" className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{total ? `${total} ${total === 1 ? 'standard' : 'standards'}` : needsCheck ? 'No standards match these filters.' : onlyOpen && !query.trim() ? 'Every standard here is marked as taught.' : 'No standard has those words.'}</p>}
      {shown.map((unit) => {
        const { total: all, taught } = unitProgress(units.find((u) => u.unit_id === unit.unit_id) || unit);
        const open = isOpen(unit);
        const panel = `standards-${unit.unit_id.replace(/[^A-Za-z0-9]+/g, '-')}`;
        return (
          <section key={unit.unit_id} className="rounded-2xl overflow-hidden" style={card}>
            <h3>
              <button type="button" aria-expanded={open} aria-controls={panel} disabled={filtered} onClick={() => setToggled((now) => ({ ...now, [unit.unit_id]: !open }))}
                className="w-full flex items-center gap-3 p-4 text-left">
                <span className="flex-1 min-w-0">
                  <span className="block text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{unit.name}</span>
                  <span className="block text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{[unit.strand, `${taught} of ${all} taught`].filter(Boolean).join(' · ')}</span>
                </span>
                {open ? <ChevronDown className="w-4 h-4 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-4 h-4 shrink-0" aria-hidden="true" />}
              </button>
            </h3>
            <div id={panel} hidden={!open} className="px-4 pb-1">
              {open && <ul>{unit.standards.map((s) => <Standard key={s.code} standard={s} review={review} comparison={comparison} onOpen={onOpen} onMark={onMark} marking={marking} />)}</ul>}
            </div>
          </section>
        );
      })}
    </div>
  );
}

/** One line for a tab that is loading or did not load. */
export function LoadState({ error, onRetry, what }) {
  return error ? (
    <div role="alert" className="rounded-card p-5" style={{ background: 'var(--red-bg, #FEF2F2)', border: '1px solid var(--border)' }}>
      <p className="text-[14px] font-bold" style={{ color: 'var(--red, #B91C1C)' }}>Lulia couldn’t load {what}.</p>
      <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>Everything you saved is still there.</p>
      <button type="button" onClick={onRetry} className="action-secondary mt-3 px-4 py-2 rounded-xl text-[13px] font-semibold">Try again</button>
    </div>
  ) : (
    <p role="status" className="inline-flex items-center gap-2 text-[14px] py-8" style={{ color: 'var(--text-mid)' }}>
      <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Loading {what}…
    </p>
  );
}
