'use client';

import { useRef, useState } from 'react';
import Image from 'next/image';
import { ZoomIn, X } from 'lucide-react';
import styles from './page.module.css';

// One saved grade 5 worksheet, rendered with the library's Sunburst water cycle diagram.
// Replace all three views together so every numbered line matches the key.
const views = [
  {
    id: 'student', label: 'Student copy', src: '/samples/water-cycle-student.webp',
    alt: 'The Water Cycle. Five blank lines point to water rising from a lake, a cloud, falling rain, a river and the lake. A word bank sits below the diagram.',
    note: 'Students use the word bank to label five parts of the water cycle.',
  },
  {
    id: 'key', label: 'Answer key', src: '/samples/water-cycle-key.webp',
    alt: 'Water cycle answer key. 1 evaporation, 2 condensation, 3 precipitation, 4 runoff, 5 collection.',
    note: 'Check each answer right on the diagram, from evaporation to collection.',
  },
  {
    id: 'ink', label: 'Ink saver', src: '/samples/water-cycle-ink.webp',
    alt: 'The same water cycle worksheet in black and white, with five numbered lines and the word bank.',
    note: 'Print a black-and-white copy with clear outlines and the same numbered lines.',
  },
];

export default function SampleSheet() {
  const [active, setActive] = useState(0);
  const dialog = useRef(null);
  const [fitWidth, setFitWidth] = useState(false);
  const view = views[active];

  function moveTab(event) {
    const next = {
      ArrowRight: (active + 1) % views.length,
      ArrowLeft: (active + views.length - 1) % views.length,
      Home: 0,
      End: views.length - 1,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setActive(next);
    event.currentTarget.children[next].focus();
  }

  const sheet = <Image src={view.src} alt={view.alt} width={1224} height={960} unoptimized />;

  return (
    <>
      <div className={styles.description}>
        <h2 id="sample-title">See what prints</h2>
        <p>Explore three views of a fifth-grade science worksheet made in Lulia.</p>
        <div role="tablist" aria-label="Worksheet views" onKeyDown={moveTab} className={styles.tabs}>
          {views.map(({ id, label }, index) => (
            <button type="button" role="tab" key={id} id={`view-${id}`}
              aria-selected={index === active} tabIndex={index === active ? 0 : -1}
              aria-controls="sample-sheet" onClick={() => setActive(index)}>
              {label}
            </button>
          ))}
        </div>
        <p className={styles.note} aria-live="polite">{view.note}</p>
      </div>
      <div id="sample-sheet" role="tabpanel" aria-labelledby={`view-${view.id}`} className={styles.folder}>
        <button type="button" aria-label="Enlarge worksheet" aria-haspopup="dialog" aria-description={view.alt}
          onClick={() => dialog.current.showModal()}>
          {sheet}
          <span><ZoomIn size={18} aria-hidden="true" /> Enlarge</span>
        </button>
      </div>
      <dialog ref={dialog} className={styles.dialog} aria-labelledby="enlarged-title" onClose={() => setFitWidth(false)}>
        <div>
          <h3 id="enlarged-title">{view.label}</h3>
          <button className={styles.zoom} type="button" onClick={() => setFitWidth(!fitWidth)}>
            {fitWidth ? 'Zoom in' : 'Fit width'}
          </button>
          <button type="button" aria-label="Close preview" onClick={() => dialog.current.close()}>
            <X aria-hidden="true" />
          </button>
        </div>
        <section key={view.id} className={fitWidth ? styles.fitted : undefined} aria-label="Enlarged worksheet" tabIndex={0}>{sheet}</section>
      </dialog>
    </>
  );
}
