'use client';
import { useEffect, useId, useState } from 'react';
import { ChevronDown, ChevronUp, ExternalLink } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { StandardCheck } from '@/components/StandardsCoverage';

const labels = {
  matched: 'Code and wording match',
  changed: 'Wording differs',
  absent: 'Code missing from publication',
  unindexed: 'No publication on file',
};

function Entries({ code, classId, stateCode, publication }) {
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const link = publication?.info_url || publication?.source_url;
  useEffect(() => {
    const request = new AbortController();
    const params = new URLSearchParams({ state_code: stateCode, compare_code: code });
    apiFetch(`/api/v1/classes/${classId}/intelligence/curriculum/state-standards?${params}`, { signal: request.signal })
      .then((data) => {
        if (data.code !== code || data.state_code !== stateCode || !data.variants?.length) throw new Error();
        if (!request.signal.aborted) setResult(data);
      })
      .catch(() => { if (!request.signal.aborted) setResult({ error: true }); });
    return () => request.abort();
  }, [attempt, classId, stateCode, code]);

  if (!result) return <p role="status" className="py-3 text-sm">Loading entries…</p>;
  if (result.error) return (
    <div role="alert" className="py-2 text-sm">
      These entries couldn’t be loaded.{' '}
      <button type="button" className="font-bold underline py-2" onClick={() => { setResult(null); setAttempt(attempt + 1); }}>Try again</button>
    </div>
  );
  return (
    <div className="mt-3 text-[13px] leading-relaxed" style={{ color: 'var(--text-mid)' }}>
      <p>Lulia leaves this code out of automatic planning. Check the edition your school uses.</p>
      {link && <a className="inline-flex items-center gap-1 font-bold py-1 underline underline-offset-2" href={link} target="_blank" rel="noreferrer">
        State publication ({publication.edition}) <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
      </a>}
      <ol className="mt-2 grid gap-2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 16rem), 1fr))' }}>
        {result.variants.map((item, i) => (
          <li key={i} className="min-w-0 bg-white rounded-xl px-3 py-3" style={{ border: '1px solid var(--border)', overflowWrap: 'anywhere' }}>
            <p className="text-[12px] font-bold">{item.framework_name || 'State framework'} · Grade {item.grade_level}</p>
            <p className="mt-1 text-sm" style={{ color: 'var(--text-dark)' }}>
              <strong>{item.code}</strong> {item.description || 'No wording provided.'}
            </p>
            <p className="mt-2 text-xs font-semibold">{labels[item.wording]}{item.count > 1 && ` · ${item.count} copies`}</p>
          </li>
        ))}
      </ol>
      {result.total > result.variants.length && <p>Showing {result.variants.length} of {result.total} entries.</p>}
    </div>
  );
}

export default function ConflictComparison({ code, comparison, review }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const Arrow = open ? ChevronUp : ChevronDown;
  return (
    <>
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}
        className="text-left text-[13px] font-bold rounded-lg" style={{ color: 'var(--text-dark)', overflowWrap: 'anywhere' }}>
        {code}{' '}
        <span className="inline-flex items-center gap-1 underline underline-offset-2">
          {open ? 'Hide entries' : 'Compare entries'} <Arrow className="h-4 w-4" aria-hidden="true" />
        </span>
        <StandardCheck review={review} code={code} />
      </button>
      <div id={id} hidden={!open}>
        {open && <Entries code={code} publication={review.publication} {...comparison} />}
      </div>
    </>
  );
}
