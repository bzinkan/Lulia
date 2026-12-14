import Link from 'next/link';
import { gradeLabel } from '@/lib/worksheetLibrary';
import { videoHost } from '@/lib/createVideo.mjs';

export function VideoAnswerKey({ rows, children }) {
  if (!rows?.length) return children;
  return <section className="p-4 space-y-4 text-sm">
    <h3 className="font-serif text-lg">Answer key with video sources</h3>
    <ol className="space-y-4">
      {rows.map(row => <li key={row.number} className="border-b pb-3 space-y-1">
        <p className="font-semibold">{row.number}. {row.question}</p>
        <p><span className="font-semibold">Answer</span> · {row.answer}</p>
        {row.corrected && <p>Teacher-corrected answer</p>}
        {row.source_text && <details>
          <summary className="cursor-pointer underline">
            {row.kind === 'video_observations' ? 'Video observation' : 'Transcript passage'}
          </summary>
          <p className="mt-1">{row.source_text}</p>
        </details>}
        {row.url && /^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}&t=\d+s$/.test(row.url) && (
          <a className="inline-block underline font-semibold" href={row.url} target="_blank" rel="noopener noreferrer">
            Watch at {Math.floor(row.seconds / 60)}:{String(row.seconds % 60).padStart(2, '0')}
          </a>
        )}
      </li>)}
    </ol>
    {children && <details><summary className="cursor-pointer font-semibold">Printable answer key</summary>{children}</details>}
  </section>;
}

export default function VideoWorksheetSource({video,printable = true}) {
  if (!video?.title || !videoHost(video.url)) return null;
  return <div className="space-y-1 text-sm">
    <p>{[gradeLabel(video.grade_level),'Source video'].filter(Boolean).join(' · ')} · <a className="font-semibold underline"
      href={video.url} target="_blank" rel="noopener noreferrer">{video.title}</a>
      {video.coverage && <span> · {video.coverage}</span>}</p>
    {printable && <p>Print class copies, then <Link className="underline" href="/grading/scan">scan completed worksheets</Link> to grade them in Lulia and review the results.</p>}
  </div>;
}
