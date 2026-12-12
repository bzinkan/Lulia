'use client';

import { useEffect, useRef, useState } from 'react';
import { apiFetch } from '@/lib/api';
import NightLabWindow, { NightLabControls } from './sheets/NightLabWindow';
import styles from './sheets/ProjectionRoom.module.css';
import { fitted, turned } from '@/lib/boardPictures.mjs';
import { dayStory, storyHeading } from '@/lib/weekStory.mjs';

/** The lesson's objectives and agenda, followed by any saved guide pictures. */
export default function BoardView({ day = null, className, guideId = null, onClose }) {
  const [result, setResult] = useState(null);
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (!guideId) return undefined;
    const controller = new AbortController();
    apiFetch(`/api/v1/assignments/${guideId}/board`, { signal: controller.signal })
      .then(pictures => { if (!controller.signal.aborted) setResult({ guideId, pictures }); })
      .catch(() => { if (!controller.signal.aborted) setResult({ guideId, pictures: { failed: true } }); });
    return () => controller.abort();
  }, [guideId]);

  const pictures = guideId && result?.guideId === guideId ? result.pictures : null;
  const first = day ? 1 : 0;
  const count = first + (pictures?.count || 0);
  const at = turned(index, 0, count);
  const showing = at - first;
  const turn = by => setIndex(now => turned(now, by, count));
  const pictureStatus = pictures?.failed ? 'The board pictures could not be opened.'
    : guideId && !pictures ? 'Opening the board pictures…' : 'No board pictures are saved for this guide.';
  return (
    <NightLabWindow title={day?.title || className || 'Board pictures'} onClose={onClose} onTurn={count > 1 ? turn : undefined}>
      <div className={styles.projectionArea}>
        {showing < 0 ? <Objectives day={day} className={className} />
          : pictures?.count && pictures.html ? <Picture pictures={pictures} index={showing} />
          : <div className={styles.empty} role="status">{pictureStatus}</div>}
      </div>
      {guideId && (
        <NightLabControls canBack={at > 0} canAdvance={at < count - 1} onTurn={turn}>
          {pictures?.count ? showing < 0 ? `Objectives, then ${pictures.count} picture${pictures.count === 1 ? '' : 's'}`
            : `Picture ${showing + 1} of ${pictures.count}` : pictureStatus}
        </NightLabControls>
      )}
    </NightLabWindow>
  );
}

/** One picture of the page that holds them all, as large as the space allows. The page runs no script. */
function Picture({ pictures, index }) {
  const box = useRef(null);
  const [scale, setScale] = useState(0);
  const { width, height, count } = pictures;
  useEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const measure = () => setScale(fitted(el.clientWidth, el.clientHeight, width, height));
    measure();
    const watcher = new ResizeObserver(measure);
    watcher.observe(el);
    return () => watcher.disconnect();
  }, [width, height]);
  return (
    <div ref={box} className="h-full w-full flex items-center justify-center overflow-hidden">
      <div style={{ width: width * scale, height: height * scale, overflow: 'hidden', flex: 'none' }}>
        <iframe title={`Board picture ${index + 1}`} sandbox="" srcDoc={pictures.html} tabIndex={-1} scrolling="no"
          style={{ width, height: height * count, maxWidth: 'none', border: 0, pointerEvents: 'none', transformOrigin: '0 0',
            transform: `scale(${scale || 0.001}) translateY(${-index * height}px)` }} />
      </div>
    </div>
  );
}

function Objectives({ day, className }) {
  const when = day.date
    ? new Date(`${day.date}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })
    : '';
  const objectives = day.learning_objectives?.length ? day.learning_objectives : day.objective ? [day.objective] : [];
  const agenda = (day.procedures || []).filter(step => step.phase);
  const story = dayStory(day);
  return (
    <div className="h-full overflow-y-auto">
      <div className={styles.boardCopy}>
        <div>
          <p className={`${styles.sub} text-[20px] font-bold`}>{[className, when].filter(Boolean).join(' · ')}</p>
          <h1 className="font-serif text-[44px] leading-tight mt-1">{day.title || 'Today'}</h1>
        </div>

        {story && (
          <section className="mt-8">
            <h2 className="text-[22px] font-bold uppercase tracking-wider">{storyHeading(story)}</h2>
            <p className="font-serif text-[48px] leading-snug mt-2">{story.question}</p>
          </section>
        )}

        <section className="mt-8">
          <h2 className="text-[22px] font-bold uppercase tracking-wider">
            Learning {objectives.length === 1 ? 'objective' : 'objectives'}
          </h2>
          {objectives.length ? (
            <ul className="mt-3 space-y-3">
              {objectives.map(text => <li key={text} className="font-serif text-[40px] leading-snug">{text}</li>)}
            </ul>
          ) : (
            <p className={`${styles.sub} mt-3 text-[24px]`}>This lesson has no learning objective yet.</p>
          )}
        </section>

        {agenda.length > 0 && (
          <section className="mt-10">
            <h2 className="text-[22px] font-bold uppercase tracking-wider">Today</h2>
            <ol className="mt-3 space-y-2">
              {agenda.map((step, index) => (
                <li key={index} className="flex items-baseline justify-between gap-6 text-[28px]"
                  style={{ borderBottom: '1px solid #504850' }}>
                  <span>{step.phase}</span>
                  {step.duration_minutes ? <span>{step.duration_minutes} min</span> : null}
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </div>
  );
}
