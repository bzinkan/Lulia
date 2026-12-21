import { ExternalLink } from 'lucide-react';
import { coverageLine, publicationDetails, publicationLine, reviewPages, standardCheck, stateGuidance } from '@/lib/stateStandards.mjs';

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
          <SourceLink href={guidance}>{review.publication.id === 'nm-science-2018' ? 'NGSS source (PDF)' : 'State guidance'}</SourceLink>}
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

export default function StandardsCoverage({ review }) {
  if (!coverageLine(review)) return null;
  const publication = review.publication;
  const summary = publicationLine(review);
  const differences = summary && (publication.missing.length || publication.unexpected.length || publication.different_wording?.length);
  return (
    <div className="text-[13px] mt-1 space-y-1 leading-relaxed" style={{ color: 'var(--text-mid)' }}>
      <p>{coverageLine(review)}</p>
      <PublicationLinks review={review} />
      {summary && <p>{summary}</p>}
      {review.source_matches?.length > 0 && publication && (
        <details>
          <summary className="cursor-pointer font-bold">Wording matched to the publication ({review.source_matches.length})</summary>
          <p>These codes had competing entries. Only one entry per code matched the published wording. The edition still needs review.</p>
          <p className="max-h-24 overflow-y-auto break-words" tabIndex={0}>{review.source_matches.join(', ')}</p>
        </details>
      )}
      {review.conflicting_codes?.length > 0 && (
        <details>
          <summary className="cursor-pointer font-bold">Codes to check</summary>
          <p className="max-h-24 overflow-y-auto break-words" tabIndex={0}>{review.conflicting_codes.join(', ')}</p>
        </details>
      )}
      {!!differences && (
        <details>
          <summary className="cursor-pointer font-bold">Compare codes</summary>
          <div className="max-h-28 overflow-y-auto break-words" tabIndex={0}>
            {publication.missing.length > 0 && <p><strong>Missing from this list</strong> · {publication.missing.join(', ')}</p>}
            {publication.different_wording?.length > 0 && <p><strong>Different wording</strong> · {publication.different_wording.join(', ')}</p>}
            {publication.unexpected.length > 0 && <p><strong>Other codes in this list</strong> · {publication.unexpected.join(', ')}</p>}
          </div>
        </details>
      )}
    </div>
  );
}
