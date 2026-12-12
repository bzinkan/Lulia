'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import styles from './Library.module.css';
import { apiFetch } from '@/lib/api';
import { CATEGORIES, PAGE_SIZE, moreLabel, workSections } from '@/lib/createdWork.mjs';

const MATERIAL_ART = {
  'Teacher guide': 'book.png', 'Study guide': 'book.png', 'Warm-up': 'lightbulb.png', Quiz: 'clipboard.png',
  'Exit ticket': 'postit.png', Reteach: 'reteach.svg', 'Student slides': 'interactive.png',
  print: 'document.png', slides: 'chalkboard.svg', plans: 'planner.png', activities: 'interactive.png', games: 'gamepad.png',
};

const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });
const deletePaths = { assignment: '/assignments', plan: '/library/work/plans', game: '/class-games' };

function workHref(item, classId) {
  if (item.type === 'game') return `/games/${item.id}`;
  if (item.type === 'plan') {
    return item.duration_type === 'week' && item.week_start_date
      ? `/next-week?${new URLSearchParams({ week: item.week_start_date, plan: item.id })}` : null;
  }
  if (item.category === 'activities' && /^https?:\/\//i.test(item.activity_url || '')) return item.activity_url;
  return `/assignments/${item.id}?${new URLSearchParams({ from: 'library', ...(classId && { class: classId }) })}`;
}

export default function CreatedWork({ classId, className, allowUnfiled = true }) {
  const [unfiled, setUnfiled] = useState(false);
  const scope = allowUnfiled && unfiled ? null : classId;
  return (
    <section aria-labelledby="created-work" className={styles.work}>
      <div className={styles.workHead}>
        <h2 id="created-work">Created work</h2>
        {classId && allowUnfiled && <label className="flex items-center gap-2 text-sm text-[var(--text-mid)]">
          <input type="checkbox" checked={unfiled} onChange={e => setUnfiled(e.target.checked)} />
          Show work without a class
        </label>}
      </div>
      {(scope || allowUnfiled) && <WorkList key={scope || 'unfiled'} classId={scope} className={className} />}
    </section>
  );
}

function WorkList({ classId, className }) {
  const [items, setItems] = useState(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [shown, setShown] = useState({});
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    const query = classId ? `?${new URLSearchParams({ class_id: classId })}` : '';
    apiFetch(`/api/v1/library/work${query}`, { signal: controller.signal, cache: 'no-store' })
      .then(result => { if (!controller.signal.aborted) setItems(result.items); })
      .catch(() => { if (!controller.signal.aborted) setLoadFailed(true); });
    return () => controller.abort();
  }, [attempt, classId]);

  async function remove(item) {
    const warnings = [`Delete “${item.title}” everywhere in Lulia?`];
    if (item.has_student_work) warnings.push('The attached papers and grades will also be deleted.');
    if (item.type === 'plan') warnings.push('The materials listed separately in the Library will stay.');
    if (!window.confirm(warnings.join('\n\n'))) return;
    setBusy(item.id);
    setMessage(null);
    try {
      await apiFetch(`/api/v1${deletePaths[item.type]}/${item.id}`, { method: 'DELETE' });
      setItems(previous => previous.filter(entry => entry.id !== item.id));
      setMessage({ text: `Deleted ${item.title} from Lulia.` });
    } catch (error) {
      if (error.status === 404) setItems(previous => previous.filter(entry => entry.id !== item.id));
      else if (error.status === 409) setMessage({ error: true, text: "Wait for Lulia to finish making this week's materials, then try again." });
      else setMessage({ error: true, text: "Lulia couldn't delete this item. Try again shortly." });
    } finally {
      setBusy(null);
    }
  }

  async function openPlan(item) {
    const tab = window.open('about:blank', '_blank');
    if (tab) tab.opener = null;
    setBusy(item.id);
    setMessage(null);
    try {
      const { pdf_url: url } = await apiFetch(`/api/v1/plans/${item.id}/export-pdf`, { method: 'POST' });
      if (tab) tab.location.href = url;
      else window.location.href = url;
    } catch {
      tab?.close();
      setMessage({ error: true, text: "Lulia couldn't open this plan. Try again shortly." });
    } finally {
      setBusy(null);
    }
  }

  if (loadFailed) return <div role="alert" className="mt-3 text-sm">
    Created work didn&apos;t load.{' '}
    <button type="button" className="font-bold underline" onClick={() => { setLoadFailed(false); setAttempt(n => n + 1); }}>Try again</button>
  </div>;
  if (!items) return <p role="status" className="mt-3 text-sm text-[var(--text-mid)]">Loading created work…</p>;

  const { matching, sections } = workSections(items, { category, search, shown });
  return (
    <div className="mt-3 space-y-4">
      {items.length > 0 && <div className={styles.filters}>
        <input type="search" aria-label="Search created work" placeholder="Search created work"
          value={search} onChange={e => { setSearch(e.target.value); setShown({}); }} />
        <select aria-label="Material type" value={category} onChange={e => { setCategory(e.target.value); setShown({}); }}>
          <option value="">All types</option>
          {CATEGORIES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </div>}
      {message && <p role={message.error ? 'alert' : 'status'} className="text-sm text-[var(--text-dark)]">{message.text}</p>}
      {!items.length && <p className={styles.empty}>
        {classId ? `No created work for ${className || 'this class'} yet.` : 'No created work without a class yet.'}
      </p>}
      {!!items.length && !matching && <p className={styles.empty}>No work matches your search.</p>}
      <div className={styles.groups}>
        {sections.map(({ id, heading, entries, hidden }) => (
          <section key={id} data-kind={id} className={styles.group}>
            <div className={styles.groupHead}>
              <h3>{heading}</h3><span>{entries.length + hidden} {entries.length + hidden === 1 ? 'item' : 'items'}</span>
            </div>
            <ul className={styles.rows}>
              {entries.map(item => {
                const href = workHref(item, classId);
                const date = item.week_start_date ? `${item.week_start_date}T12:00:00` : item.created_at;
                const making = item.type === 'plan' && ['approved', 'generating'].includes(item.status);
                return <li key={`${item.type}:${item.id}`} className={styles.row}>
                  <span className={styles.materialArt} data-category={item.category}>
                    <Image src={`/icons/${MATERIAL_ART[item.label] || MATERIAL_ART[item.category] || 'document.png'}`} width={42} height={42} alt="" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="break-words text-sm font-semibold text-[var(--text-dark)]">{item.title}</p>
                    <p className="mt-0.5 text-xs text-[var(--text-mid)]">
                      {[item.label, date ? DATE.format(new Date(date)) : null, item.version > 1 ? `Version ${item.version}` : null,
                        making || item.status === 'writing' ? 'In progress' : null].filter(Boolean).join(' · ')}
                    </p>
                  </div>
                  <div className={styles.actions}>
                    {href ? <Link href={href} prefetch={false} aria-label={`Open ${item.title}`} className="font-bold underline">Open</Link>
                      : <button type="button" disabled={Boolean(busy)} onClick={() => openPlan(item)}
                          aria-label={`Open ${item.title}`} className="font-bold underline disabled:opacity-50">Open</button>}
                    <button type="button" disabled={Boolean(busy) || making} onClick={() => remove(item)}
                      aria-label={`Delete ${item.title}`} className="rounded-md px-2 py-1 text-[var(--text-mid)] underline disabled:opacity-50">
                      Delete
                    </button>
                  </div>
                </li>;
              })}
            </ul>
            {hidden > 0 && <button type="button" aria-label={`${moreLabel({ hidden })} in ${heading}`}
              onClick={() => setShown(previous => ({ ...previous, [id]: entries.length + PAGE_SIZE }))}
              className={styles.more}>{moreLabel({ hidden })}</button>}
          </section>
        ))}
      </div>
    </div>
  );
}
