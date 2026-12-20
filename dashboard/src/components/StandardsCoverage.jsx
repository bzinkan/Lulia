import { coverageLine, publicationLine, standardCheck } from '@/lib/stateStandards.mjs';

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
  const link = publication?.info_url || publication?.source_url || (review.status === 'verified' && review.source_url);
  const summary = publicationLine(review);
  const differences = summary && (publication.missing.length || publication.unexpected.length || publication.different_wording?.length);
  return (
    <div className="text-[13px] mt-1 space-y-1 leading-relaxed" style={{ color: 'var(--text-mid)' }}>
      <p>
        {coverageLine(review)}
        {link && <> · <a href={link} target="_blank" rel="noreferrer" className="font-bold underline underline-offset-2">
          {publication ? <>State publication ({publication.edition})</> : 'View source'}
        </a></>}
      </p>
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
      {publication?.transition && <p>{publication.transition}{' '}
        <a href={publication.guidance_url} target="_blank" rel="noreferrer" className="font-bold underline underline-offset-2">State guidance</a>
      </p>}
    </div>
  );
}
