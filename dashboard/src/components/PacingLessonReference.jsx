import { ExternalLink } from 'lucide-react';

const edHost = /^https:\/\/(?:www\.)?hmhco\.com/i;
const edLesson = /^\/ui\/#\/(?:discover\/[A-Za-z0-9_-]+|allResources\/[A-Za-z0-9_-]+\/pCID\/[A-Fa-f0-9]{32})$/;

function lessonUrl(value) {
  const href = typeof value === 'string' ? value.trim() : '';
  const host = href.match(edHost);
  return host && edLesson.test(href.slice(host[0].length)) ? href : null;
}

export default function PacingLessonReference({ lesson }) {
  if (!lesson) return null;

  const path = [[lesson.program, lesson.edition].filter(Boolean).join(' · '), lesson.unit_name, lesson.title]
    .filter(Boolean).join(' › ');
  const url = lessonUrl(lesson.hmh_url);

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]" style={{ color: 'var(--text-mid)' }}>
      {path && <span>{path}</span>}
      {url && (
        <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-bold underline underline-offset-2"
          style={{ color: 'var(--coral)' }}>
          Open in HMH <ExternalLink aria-hidden="true" className="w-3 h-3" />
        </a>
      )}
    </div>
  );
}
