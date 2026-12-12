'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { DeckPresentation, readDeck } from './ProjectionDeck';
import styles from './ProjectionRoom.module.css';

export default function NightLab({ assignmentId, onClose }) {
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!assignmentId) return undefined;
    const controller = new AbortController();
    setResult(null);
    apiFetch(`/api/v1/assignments/${encodeURIComponent(assignmentId)}`, { signal: controller.signal })
      .then(material => {
        if (controller.signal.aborted) return;
        const deck = ['slide_deck', 'slides'].includes(material.output_template_id) && material.student_html
          ? readDeck(material.student_html) : null;
        setResult({ id: assignmentId, title: material.title, deck });
      })
      .catch(() => { if (!controller.signal.aborted) setResult({ id: assignmentId, failed: true }); });
    return () => controller.abort();
  }, [assignmentId, attempt]);

  const current = result?.id === assignmentId ? result : null;
  return (
    <DeckPresentation key={assignmentId} title={current?.title || 'Teaching slides'} deck={current?.deck}
      materialHref={assignmentId ? `/assignments/${encodeURIComponent(assignmentId)}` : undefined} onClose={onClose}>
      {!assignmentId ? <p>No teaching deck is selected.</p>
        : !current ? <p role="status">Opening teaching slides…</p>
        : current.failed ? <div role="alert">
          <p>The teaching slides could not be opened.</p>
          <button type="button" className={styles.retry} onClick={() => setAttempt(n => n + 1)}>Try again</button>
        </div> : null}
    </DeckPresentation>
  );
}
