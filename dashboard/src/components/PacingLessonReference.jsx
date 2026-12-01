import { ExternalLink } from 'lucide-react';
import { ownWords } from '../lib/hmhMatch.mjs';

const edHost = /^https:\/\/(?:www\.)?hmhco\.com/i;
const edLesson = /^\/ui\/#\/(?:discover\/[A-Za-z0-9_-]+|allResources\/[A-Za-z0-9_-]+\/pCID\/[A-Fa-f0-9]{32})$/;

function lessonUrl(value) {
  const href = typeof value === 'string' ? value.trim() : '';
  const host = href.match(edHost);
  return host && edLesson.test(href.slice(host[0].length)) ? href : null;
}

/** What the textbook gives the day's lesson, in the way the class uses HMH (Phase 108). */
export function textbookParts(lesson) {
  const parts = [];
  if (lesson?.book_pages) parts.push({ key: 'pages', text: `Student book pp. ${lesson.book_pages}` });
  for (const piece of lesson?.hmh_pieces || []) {
    if (piece?.title) parts.push({ key: `${piece.title}|${piece.component}`, text: piece.title, note: piece.kind === 'online' ? 'HMH online' : piece.component });
  }
  return parts;
}

export default function PacingLessonReference({ lesson }) {
  if (!lesson) return null;

  const path = [[lesson.program, lesson.edition].filter(Boolean).join(' · '), lesson.unit_name, lesson.title]
    .filter(Boolean).join(' › ');
  const url = lessonUrl(lesson.hmh_url);
  const parts = textbookParts(lesson);
  const own = ownWords(lesson.hmh_own);

  return (
    <div className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {path && <span>{path}</span>}
        {url && (
          <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-bold underline underline-offset-2"
            style={{ color: 'var(--coral)' }}>
            Open in HMH <ExternalLink aria-hidden="true" className="w-3 h-3" />
          </a>
        )}
      </div>
      {parts.length > 0 && (
        <p className="mt-1" aria-label="From your HMH book">
          <b style={{ color: 'var(--text-dark)' }}>From your HMH book:</b>{' '}
          {parts.map((part, i) => (
            <span key={part.key}>{i ? ' · ' : ''}{part.text}{part.note && <span style={{ color: 'var(--text-light)' }}> ({part.note})</span>}</span>
          ))}
        </p>
      )}
      {own && (
        <p className="mt-1" aria-label="Made by Lulia">
          <b style={{ color: 'var(--text-dark)' }}>Lulia makes for this lesson:</b> {own}, in place of HMH&apos;s.
        </p>
      )}
    </div>
  );
}
