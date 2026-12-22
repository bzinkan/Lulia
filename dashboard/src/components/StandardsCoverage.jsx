'use client';

import { useRef, useState } from 'react';
import { Copy, ExternalLink, Pin, Search, X } from 'lucide-react';
import { comparisonGroups, coverageLine, publicationDetails, publicationLine, referenceGuide, referencePage, reviewPages, standardCheck, stateGuidance } from '@/lib/stateStandards.mjs';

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

export function PublicationLinks({ review, inCurriculum }) {
  const pages = reviewPages(review);
  return (
    <>
      <StatePublication review={review} inCurriculum={inCurriculum} />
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

function StatePublication({ review, inCurriculum }) {
  const details = publicationDetails(review);
  if (!details) {
    const guide = stateGuidance(review);
    if (!guide) return null;
    return (
      <div className="mt-1 break-words rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg, #FEF3C7)', color: '#713d18' }}>
        <strong>State guidance only</strong> · {guide.note}{' '}
        <span className="inline-flex max-w-full flex-wrap gap-x-4 align-middle">
          <SourceLink href={guide.url}>{guide.label}</SourceLink>
          {guide.compareUrl && <SourceLink href={guide.compareUrl}>{guide.compareLabel}</SourceLink>}
        </span>
        {guide.localList && <div className="mt-2 block border-t border-amber-900/20 pt-2">
          <strong>For your grade 9 elective</strong>
          <span className="block">Match the course title and school year to your school’s syllabus. Ask for the local standards if the syllabus lists only topics.</span>
          <p className="mt-2 rounded-lg bg-white/70 p-3">{guide.localRequest}</p>
          <p className="my-1.5">Fill in the course and year after copying. Lulia won’t send anything.</p>
          <CopyReferences text={guide.localRequest} label="Copy request for my school" success="Request copied." />
          {!inCurriculum && <SourceLink href={guide.localList}>View or upload the local list in My Standards</SourceLink>}
        </div>}
      </div>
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

function CopyReferences({ text, label = 'Copy shown references', success = 'Copied with PDF links.' }) {
  const [result, setResult] = useState('');
  const button = useRef(null);

  async function copy() {
    if (result === 'pending') return;
    setResult('pending');
    try {
      await navigator.clipboard.writeText(text);
      setResult('copied');
    } catch {
      setResult('manual');
    }
  }

  function selectText(node) {
    if (node && document.activeElement === button.current) {
      node.focus();
      node.select();
    }
  }

  return (
    <div className="mb-2 text-emerald-950">
      <div className="flex flex-wrap items-center gap-x-3">
        <button type="button" ref={button} aria-disabled={result === 'pending'} onClick={copy}
          className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-emerald-950/30 bg-white px-3 font-bold hover:bg-emerald-50">
          <Copy size={16} aria-hidden /> {label}
        </button>
        <span aria-live="polite">
          {result === 'copied' && success}
          {result === 'manual' && 'Clipboard unavailable. Select the text and use Copy.'}
        </span>
      </div>
      {result === 'manual' && (
        <textarea ref={selectText} readOnly aria-label={label + ' manually'} rows={5}
          className="mt-2 block w-full rounded-lg border border-emerald-950/30 bg-white p-2 text-base"
          onFocus={event => event.target.select()} value={text} />
      )}
    </div>
  );
}

function CompareCodes({ review }) {
  const [query, setQuery] = useState('');
  const [topic, setTopic] = useState('');
  const [page, setPage] = useState(0);
  const [pinned, setPinned] = useState([]);
  const search = useRef(null);
  const guide = referenceGuide(review, { topic, page, query, pinned });
  const groups = guide?.groups ?? comparisonGroups(review, query);
  if (!guide && !groups.length && (!query || !comparisonGroups(review).length)) return null;
  function togglePin(code) {
    setPinned(current => current.includes(code) ? current.filter(item => item !== code) : [...current, code]);
  }
  function reset() {
    setTopic('');
    setPage(0);
    setQuery('');
    search.current?.focus();
  }
  const count = new Set(groups.flatMap(group => group.codes)).size;
  return (
    <details className="mt-2 rounded-xl border border-emerald-950/15 bg-white/60 px-3">
      <summary className="cursor-pointer py-2.5 text-sm font-bold text-emerald-950 focus-visible:outline-offset-2">
        {guide?.preview ? `Explore ${guide.total} lesson topics · ${guide.preview.scope}`
          : review.status === 'national_fallback' || review.status === 'unavailable'
            ? 'Browse published state codes' : 'Compare standard codes'}
      </summary>
      {guide && (
        <div className="mb-2 rounded-lg bg-[#edf2ec] p-2.5 text-emerald-950">
          {guide.preview ? (
            <p><strong>Read only · Awaiting review.</strong> Open a topic for the original wording.
              Pin topics across searches and copy their links before leaving. Pins don’t add codes to plans or mark anything taught.</p>
          ) : <p><strong>Read only.</strong> Open a code to see its PDF page. These codes can’t be added to a plan here.</p>}
          <div className="mt-2 flex flex-wrap gap-2">
            <label className="min-w-0 flex-[2_1_12rem] font-bold">
              Topic
              <select value={topic} onChange={event => { setTopic(event.target.value); setPage(0); }}
                className="mt-1 block min-h-11 w-full rounded-md border border-emerald-950/30 bg-white px-2 text-base font-medium">
                <option value="">All topics</option>
                {guide.topics.map(item => (
                  <option key={item.label} value={item.label}>{item.label} ({item.count})</option>
                ))}
              </select>
            </label>
            <label className="min-w-0 flex-[1_1_8rem] font-bold">
              PDF page
              <select value={page} onChange={event => setPage(Number(event.target.value))}
                className="mt-1 block min-h-11 w-full rounded-md border border-emerald-950/30 bg-white px-2 text-base font-medium">
                <option value={0}>All pages</option>
                {guide.pages.map(number => <option key={number} value={number}>Page {number}</option>)}
              </select>
            </label>
          </div>
        </div>
      )}
      <label className="flex items-center gap-2 rounded-lg border border-emerald-950/30 bg-white px-3 focus-within:ring-2 focus-within:ring-emerald-700">
        <Search aria-hidden="true" className="h-4 w-4 shrink-0" />
        <input
          ref={search} type="search" aria-label={guide?.preview ? 'Find a lesson topic or code' : 'Find a standard code'} placeholder={guide?.preview
            ? `Try ${guide.preview.example}` : review.publication?.reference_pages ? 'Try a topic or part of a code' : 'Enter part of a code'}
          className="min-w-0 flex-1 bg-transparent py-2 text-base text-emerald-950 placeholder:text-slate-600 focus-visible:!outline-none"
          value={query} maxLength={120}
          onChange={event => setQuery(event.target.value)}
          onKeyDown={event => { if (event.key === 'Enter') event.preventDefault(); }}
        />
      </label>
      <div className="flex flex-wrap items-center justify-between gap-x-2 py-1 text-emerald-950">
        <p role="status" className="py-1.5">
          {guide ? count + ' of ' + guide.total + (guide.total === 1 ? ' code' : ' codes')
            + (count ? '' : ' · Try a different topic, page or search.')
            : count ? count + (count === 1 ? ' code' : ' codes') + (groups.length > 1 && !review.publication?.reference_pages ? ' · Codes can appear in several groups.' : '')
            : 'No codes found. Try a shorter search.'}
        </p>
        {(query || topic || page > 0) && (
          <button type="button" className="min-h-11 font-bold text-emerald-900 underline underline-offset-2" onClick={reset}>
            {topic || page ? 'Clear filters' : 'Clear search'}
          </button>
        )}
      </div>
      {guide?.pinText ? (
        <div className="mb-2 rounded-lg border border-emerald-900/20 bg-[#edf2ec] p-2.5 text-emerald-950">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <strong role="status">{guide.pins.length} pinned for copying</strong>
            <button type="button" className="min-h-11 font-bold underline underline-offset-2"
              onClick={() => { setPinned([]); search.current?.focus(); }}>Clear pins</button>
          </div>
          <div className="flex flex-wrap items-start gap-x-3">
            <ul aria-label="Pinned references" className="mb-2 flex max-h-28 min-w-0 flex-1 basis-48 flex-wrap gap-1 overflow-y-auto">
              {guide.pins.map(code => (
                <li key={code}>
                  <button type="button" aria-label={'Unpin ' + code + ' · ' + guide.preview.titles[code]}
                    title={guide.preview.titles[code]} onClick={() => { togglePin(code); search.current?.focus(); }}
                    className="inline-flex min-h-11 items-center gap-1 rounded-lg border border-emerald-950/20 bg-white px-2 font-mono hover:bg-emerald-50 focus-visible:-outline-offset-2">
                    {code} <X aria-hidden size={14} />
                  </button>
                </li>
              ))}
            </ul>
            <CopyReferences key={guide.pinText} text={guide.pinText} label="Copy pinned references" />
          </div>
        </div>
      ) : guide?.copyText && <CopyReferences key={guide.copyText} text={guide.copyText} />}
      {count > 0 && (
        <div className="max-h-64 divide-y divide-emerald-950/10 overflow-y-auto pb-2 focus-visible:outline-offset-2"
          tabIndex={0} role="region" aria-label={guide ? 'Published codes by topic' : 'Codes by review reason'}
          key={[topic, page, query].join('/')}>
          {groups.map(({ label, codes, note }) => (
            <div key={label} className="py-2">
              <p className="font-bold text-emerald-950">{label} ({codes.length})</p>
              {note && <p>{note}</p>}
              <ul className={guide?.preview ? 'mt-1.5 grid gap-2 [grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))]' : 'mt-1.5 flex flex-wrap gap-1.5'}>
                {codes.map(code => {
                  const target = referencePage(review, code);
                  const title = guide?.preview?.titles[code];
                  if (title && target) return (
                    <li key={code} className="flex min-w-0 rounded-lg border border-emerald-950/15 bg-white text-emerald-950">
                      <a href={target.href} target="_blank" rel="noopener noreferrer"
                        className="flex min-w-0 flex-1 items-center justify-between gap-2 rounded-l-lg px-2 py-2 hover:bg-emerald-50 focus-visible:-outline-offset-2">
                        <span className="min-w-0 break-words">
                          <strong className="block text-sm">{title}</strong>
                          <span className="font-mono text-xs">{code}</span> · PDF p. {target.page}
                          <span className="sr-only"> (opens in a new tab)</span>
                        </span>
                        <ExternalLink className="h-4 w-4 shrink-0" aria-hidden />
                      </a>
                      <button type="button" aria-label={'Pin ' + code + ' · ' + title + ' for copying'}
                        aria-pressed={guide.pins.includes(code)} onClick={() => togglePin(code)}
                        className="flex min-h-11 w-11 shrink-0 flex-col items-center justify-center gap-1 rounded-r-lg border-l border-emerald-950/15 text-xs font-bold hover:bg-emerald-50 aria-pressed:bg-emerald-900 aria-pressed:text-white focus-visible:-outline-offset-2">
                        <Pin aria-hidden size={16} fill={guide.pins.includes(code) ? 'currentColor' : 'none'} />Pin
                      </button>
                    </li>
                  );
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

export default function StandardsCoverage({ review, inCurriculum = false }) {
  const coverage = coverageLine(review);
  if (!coverage) return null;
  const summary = publicationLine(review);
  return (
    <div className="text-[13px] mt-1 space-y-1 leading-relaxed" style={{ color: 'var(--text-mid)' }}>
      <p>{coverage}</p>
      <PublicationLinks review={review} inCurriculum={inCurriculum} />
      {summary && <p>{summary}</p>}
      <CompareCodes key={[review.key, review.publication?.id, review.status].join('/')} review={review} />
    </div>
  );
}
