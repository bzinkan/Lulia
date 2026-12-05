'use client';
import { useState } from 'react';
import ItemCard, { Quiet } from './ItemCard';
import { problemText, useLulia } from './LuliaContext';

const FIRST_SHOWN = 3;

export function waitingLine(count) {
  if (!count) return 'Nothing is waiting';
  return `${count} ${count === 1 ? 'thing is' : 'things are'} waiting`;
}

/** Items waved off until tomorrow, with a way back and a way to stop them for good. */
export function LaterList({ items }) {
  const lulia = useLulia();
  const [error, setError] = useState(null);
  if (!items?.length) return null;
  const attempt = (work) => { setError(null); work().catch((e) => setError(problemText(e))); };
  return (
    <section aria-label="Back tomorrow" className="space-y-1.5">
      <h3 className="text-[13px] font-extrabold" style={{ color: 'var(--text-mid)' }}>Lulia will bring these up tomorrow</h3>
      {items.map((item) => (
        <div key={item.item_id} className="flex flex-wrap items-center gap-2">
          <span className="flex-1 min-w-[180px] text-[13.5px]" style={{ color: 'var(--text-dark)' }}>{item.title}</span>
          <Quiet onClick={() => attempt(() => lulia.back(item.item_id))}>Bring it back</Quiet>
          <Quiet onClick={() => attempt(() => lulia.dismiss(item.item_id))}>Do not bring it up</Quiet>
        </div>
      ))}
      {error && <p role="alert" className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>}
    </section>
  );
}

/** The morning note: the day, a headline and what the day holds. Null when Lulia's note could not load. */
export function MorningNote() {
  const lulia = useLulia();
  if (!lulia) return null;
  const { today, failed } = lulia;
  if (!today) {
    if (failed) return null;                // the rest of the page still works
    return <div className="h-32 rounded-[18px] animate-pulse" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }} />;
  }
  const { note } = today;
  return (
    <section aria-labelledby="lulia-note" className="px-6 py-5 rounded-[18px]" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' }}>
      <p className="text-[13px] font-extrabold" style={{ color: 'var(--text-mid)' }}>{note.day}</p>
      <h1 id="lulia-note" className="font-serif text-[28px] leading-tight mb-2" style={{ color: 'var(--text-dark)' }}>{note.headline}</h1>
      <ul className="list-disc pl-5 space-y-0.5 text-[15px]" style={{ color: 'var(--text-dark)' }}>
        {note.lines.map((line) => <li key={line}>{line}</li>)}
      </ul>
    </section>
  );
}

/** What is waiting in the open class, with what Lulia will bring up tomorrow. Null when nothing is. */
export function WaitingList() {
  const lulia = useLulia();
  const [showAll, setShowAll] = useState(false);
  const today = lulia?.today;
  if (!today) return null;
  const { items, later } = today;
  if (!items.length && !later.length) return null;
  const shown = showAll ? items : items.slice(0, FIRST_SHOWN);
  return (
    <section aria-labelledby="lulia-waiting" className="space-y-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="lulia-waiting" className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>Waiting for you</h2>
        <span className="text-[13.5px] font-bold" style={{ color: 'var(--text-mid)' }}>{waitingLine(items.length)}</span>
      </div>
      {shown.map((item) => <ItemCard key={item.item_id} item={item} />)}
      {items.length > FIRST_SHOWN && (
        <Quiet onClick={() => setShowAll(!showAll)}>{showAll ? 'Show fewer' : `Show ${items.length - FIRST_SHOWN} more`}</Quiet>
      )}
      <LaterList items={later} />
    </section>
  );
}

/** The note, then what is waiting: the two together, for a page that stacks them. */
export default function LuliaToday() {
  return (
    <div className="space-y-4">
      <MorningNote />
      <WaitingList />
    </div>
  );
}
