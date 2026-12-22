'use client';

import { useState } from 'react';
import { ExternalLink, Search } from 'lucide-react';
import { comparisonGroups, coverageLine, publicationDetails, publicationLine, referencePage, reviewPages, standardCheck, stateGuidance } from '@/lib/stateStandards.mjs';

function SourceLink({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer"
      className="inline-flex items-center gap-1 min-h-8 rounded font-bold underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">
      {children}
      <ExternalLink className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

export function PublicationLinks({ review }) {
  const pages = reviewPages(review);
  return (
    <>
      <StatePublication review={review} />
      {pages.length > 0 && (
        <details className="my-2 rounded-lg border border-amber-800/25 bg-[#fffaed] px-3 py-2 text-[#603910]">
          <summary className="cursor-pointer font-bold">Check grade and wording ({pages.length})</summary>
          <ul className="divide-y divide-amber-800/20">
            {pages.map(({ code, label, href, page, related }) => (
              <li key={code} className="py-2 break-words">
                <strong>{code}</strong> · {label}
                <div className="flex flex-wrap gap-x-4">
                  <SourceLink href={href}>{code} · PDF page {page}</SourceLink>
                  {related && <SourceLink href={related}>{code} · Related guide</SourceLink>}
                </div>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

function StatePublication({ review }) {
  const details = publicationDetails(review);
  if (!details) {
    const guide = stateGuidance(review);
    if (!guide) return null;
    return (
      <p className="mt-1 break-words rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg, #FEF3C7)', color: '#713d18' }}>
        <strong>State guidance only</strong> · {guide.note}{' '}
        <SourceLink href={guide.url}>{guide.label}</SourceLink>
      </p>
    );
  }
  const { agency, source, fileType, edition, referenceOnly, transition, guidance } = details;
  return (
    <div className="mt-1 break-words">
      <div className="flex flex-wrap items-center gap-x-3">
        <span className="font-semibold">
          {referenceOnly ? 'State reference only' : 'State publication'}{edition && ' · ' + edition}
        </span>
        {agency && <SourceLink href={agency}>State standards page</SourceLink>}
        {source && <SourceLink href={source}>View source{fileType && ' (' + fileType + ')'}</SourceLink>}
      </div>
      {transition && <p className="mt-1 rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg, #FEF3C7)', color: '#713d18' }}>
        <strong>Source notes</strong> · {transition}{' '}
        {guidance && guidance !== agency && guidance !== source &&
          <SourceLink href={guidance}>{review.publication.id === 'nm-science-2018' ? 'NGSS source (PDF)'
            : review.publication.id === 'nm-ela-2010' ? 'Common Core ELA (PDF)'
            : review.publication.id === 'or-social-2024' ? 'Compare both on PDF page 12'
            : review.publication.id === 'sc-social-2019' ? 'Correction notice (PDF)' : 'State guidance'}</SourceLink>}
      </p>}
    </div>
  );
}

export function StandardCheck({ review, code }) {
  const text = standardCheck(review, code);
  return text ? (
    <span className="mt-1 block w-fit rounded-md px-2 py-1 text-[12px] font-semibold leading-snug"
      style={{ background: 'var(--amber-bg, #FEF3C7)', color: '#713d18' }}>
      {text}
    </span>
  ) : null;
}

function CompareCodes({ review }) {
  const [query, setQuery] = useState('');
  const all = comparisonGroups(review);
  if (!all.length) return null;
  const groups = query ? comparisonGroups(review, query) : all;
  const count = new Set(groups.flatMap(group => group.codes)).size;
  return (
    <details className="mt-2 rounded-xl border border-emerald-950/15 bg-white/60 px-3">
      <summary className="cursor-pointer py-2.5 text-sm font-bold text-emerald-950 focus-visible:outline-offset-2">
        {review.status === 'national_fallback' || review.status === 'unavailable'
          ? 'Browse published state codes' : 'Compare standard codes'}
      </summary>
      <label className="flex items-center gap-2 rounded-lg border border-emerald-950/30 bg-white px-3 focus-within:ring-2 focus-within:ring-emerald-700">
        <Search aria-hidden="true" className="h-4 w-4 shrink-0" />
        <input
          type="search" aria-label="Find a standard code" placeholder={review.publication?.reference_pages ? 'Try a topic or part of a code' : 'Enter part of a code'}
          className="min-w-0 flex-1 bg-transparent py-2 text-base text-emerald-950 placeholder:text-slate-600 focus-visible:!outline-none"
          value={query} maxLength={120}
          onChange={event => setQuery(event.target.value)}
          onKeyDown={event => { if (event.key === 'Enter') event.preventDefault(); }}
        />
      </label>
      <div className="flex flex-wrap items-center justify-between gap-x-2 py-1 text-emerald-950">
        <p role="status" className="py-1.5">
          {count ? count + (count === 1 ? ' code' : ' codes') + (groups.length > 1 && !review.publication?.reference_pages ? ' · Codes can appear in several groups.' : '')
            : 'No codes found. Try a shorter search.'}
        </p>
        {query && <button type="button" className="min-h-9 font-bold text-emerald-900 underline underline-offset-2" onClick={() => setQuery('')}>Clear search</button>}
      </div>
      {count > 0 && (
        <div className="max-h-64 divide-y divide-emerald-950/10 overflow-y-auto pb-2 focus-visible:outline-offset-2"
          tabIndex={0} role="region" aria-label="Codes by review reason" key={query}>
          {groups.map(({ label, codes, note }) => (
            <div key={label} className="py-2">
              <p className="font-bold text-emerald-950">{label} ({codes.length})</p>
              {note && <p>{note}</p>}
              <ul className="mt-1.5 flex flex-wrap gap-1.5">
                {codes.map(code => {
                  const target = referencePage(review, code);
                  return (
                    <li key={code} className="max-w-full break-words rounded-md bg-[#edf2ec] px-2 py-0.5 font-mono text-xs text-emerald-950">
                      {target ? (
                        <SourceLink href={target.href}>
                          <span>{code} <span className="font-sans">· PDF p. {target.page}</span></span>
                        </SourceLink>
                      ) : code}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      )}
    </details>
  );
}

export default function StandardsCoverage({ review }) {
  const coverage = coverageLine(review);
  if (!coverage) return null;
  const summary = publicationLine(review);
  return (
    <div className="text-[13px] mt-1 space-y-1 leading-relaxed" style={{ color: 'var(--text-mid)' }}>
      <p>{coverage}</p>
      <PublicationLinks review={review} />
      {summary && <p>{summary}</p>}
      <CompareCodes key={[review.key, review.publication?.id, review.status].join('/')} review={review} />
    </div>
  );
}
