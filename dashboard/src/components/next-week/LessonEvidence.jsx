import { lessonEvidence } from '@/lib/lessonCollection.mjs';

export default function LessonEvidence({ day, background = 'var(--cream)' }) {
  const data = lessonEvidence(day);
  if (!data) return null;
  return (
    <div role="region" aria-label="Lesson data preview" tabIndex={0}
      className="mt-3 max-w-full overflow-x-auto rounded-lg border border-stone-300 bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">
      <table className="w-full border-collapse text-left text-[13px] leading-snug tabular-nums">
        <caption className="px-3 py-2 text-left font-bold [overflow-wrap:anywhere]">{data.caption}</caption>
        <thead style={{ background }}>
          <tr>{data.headings.map((heading, i) => (
            <th scope="col" key={i} className="min-w-20 border-y border-stone-300 px-3 py-2 align-bottom [overflow-wrap:anywhere]">{heading}</th>
          ))}</tr>
        </thead>
        <tbody className="divide-y divide-stone-200">
          {data.rows.map((row, i) => <tr key={i}>
            {row.map((cell, j) => <td key={j} className="px-3 py-2 align-top [overflow-wrap:anywhere]">{cell}</td>)}
          </tr>)}
        </tbody>
      </table>
    </div>
  );
}
