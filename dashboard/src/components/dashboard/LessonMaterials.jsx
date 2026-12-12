'use client';

import Link from 'next/link';
import Image from 'next/image';
import { useQueries } from '@tanstack/react-query';
import { Check, Play, Printer } from 'lucide-react';
import { useClassContext } from '@/components/ClassContext';
import { useLulia } from '@/components/lulia/LuliaContext';
import { WaitingList } from '@/components/lulia/LuliaToday';
import { materialKind } from '@/components/calendar/calendarShared';
import { apiFetch } from '@/lib/api';
import { fromToday } from '@/lib/materialView.mjs';
import { dayWords } from '@/lib/printShelf.mjs';
import { SubjectIcon } from '@/lib/subjectIcons';
import styles from './Fieldnotes.module.css';

export function isTeachingDeck(material) {
  return material.delivery !== 'student_slides' &&
    (material.output_template_id === 'slide_deck' || material.output_template_id === 'slides');
}

// Use only inline raster data from the teacher's saved material. The worksheet
// header can have a decorative stamp unrelated to the actual lesson.
function embeddedArt(value) {
  if (typeof value !== 'string') return null;
  if (/^data:image\/(?:png|jpeg|webp);base64,/i.test(value)) return value;
  const format = value.startsWith('/9j/') ? 'jpeg' : value.startsWith('iVBORw0KG') ? 'png'
    : value.startsWith('UklGR') ? 'webp' : null;
  return format ? `data:image/${format};base64,${value}` : null;
}

async function readIllustration(id, signal) {
  const assignment = await apiFetch(`/api/v1/assignments/${id}`, { signal });
  const content = assignment.content_json;
  const stored = embeddedArt(content?.worksheet_artwork) || embeddedArt(content?.artwork?.scene)
    || embeddedArt(content?.slide_artwork);
  if (stored) return stored;
  // The inert template never runs saved scripts or fetches third-party images.
  const page = document.createElement('template');
  page.innerHTML = assignment.student_html || '';
  for (const img of page.content.querySelectorAll('img[src]:not(.lk-art)')) {
    const src = embeddedArt(img.getAttribute('src'));
    if (src) return src;
  }
  return null;
}

export function useLessonArt(materials) {
  const { teacherId, activeClassId } = useClassContext();
  const deck = materials.find(isTeachingDeck);
  const guide = materials.find(m => m.output_template_id === 'teacher_guide');
  // Bound the number of assignment requests even on a day with many materials.
  const candidates = [...new Set([deck, guide, ...materials.filter(m => m.printable)].filter(Boolean))].slice(0, 4);
  const queries = useQueries({
    queries: candidates.map(m => ({
      queryKey: ['lesson-art', teacherId, activeClassId, m.assignment_id, m.version],
      queryFn: ({ signal }) => readIllustration(m.assignment_id, signal),
      enabled: Boolean(teacherId && activeClassId),
      staleTime: 300000,
      retry: false,
    })),
  });
  const images = new Map(candidates.map((m, i) => [m.assignment_id, queries[i].data]));
  const photo = images.get(deck?.assignment_id) || images.get(guide?.assignment_id);
  const diagram = materials.filter(m => m.printable).map(m => images.get(m.assignment_id))
    .filter(src => src && src !== photo).at(-1);
  return { photo, diagram, images };
}

export function LessonArt({ art }) {
  const { activeClass } = useClassContext();
  const { photo, diagram } = art;
  return (
    <figure className={styles.art} aria-hidden="true">
      <div className={styles.lens}>
        {photo ? <Image src={photo} alt="" fill unoptimized className={styles.photo} />
          : <SubjectIcon subject={activeClass?.subject} className={styles.subject} />}
      </div>
      {diagram && (
        <div className={styles.specimen}>
          <Image src={diagram} alt="" fill unoptimized />
        </div>
      )}
    </figure>
  );
}

export function MaterialCards({ materials, art }) {
  const { environment } = useClassContext();
  return (
    <ul className={styles.cards}>
      {materials.map(m => {
        const [, , label] = materialKind(m.output_template_id, m.delivery, m.job, environment);
        const picture = art.images.get(m.assignment_id);
        const slides = isTeachingDeck(m);
        return (
          <li key={m.assignment_id}>
            <Link href={`/assignments/${m.assignment_id}${fromToday()}`} className={styles.card}>
              <span className={styles.thumb} aria-hidden="true">
                {slides ? (
                  <span className={styles.deck}>
                    {picture && <Image src={picture} alt="" fill unoptimized />}
                    <span><Play size={15} fill="currentColor" /></span>
                  </span>
                ) : (
                  <span className={styles.paper}>
                    <strong>{m.title || label}</strong>
                    {picture ? <Image src={picture} alt="" width={112} height={65} unoptimized />
                      : <span className={styles.typeLines} />}
                  </span>
                )}
              </span>
              <span className={styles.name}>{m.title || label}</span>
              <span className={styles.kind}>{label}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function BeforeClass({ materials, onPrint }) {
  const { today } = useLulia() || {};
  const printable = materials.filter(m => m.printable);
  if (!printable.length && !today?.items?.length && !today?.later?.length) return null;
  return (
    <aside className={styles.prep}>
      <h2>Before class</h2>
      {printable.map(m => (
        <button type="button" key={m.assignment_id} onClick={() => onPrint(m)}
          className={styles.print} aria-label={`${m.printed_at ? 'Print again' : 'Print'} ${m.title}`}>
          {m.printed_at ? <Check size={17} aria-hidden /> : <Printer size={17} aria-hidden />}
          <span>{m.title}<small>{m.printed_at ? `Printed ${dayWords(m.printed_at.slice(0, 10))} · Print again` : 'Print'}</small></span>
        </button>
      ))}
      <WaitingList compact />
    </aside>
  );
}
