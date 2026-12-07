'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { CATEGORIES, PAGE_SIZE, moreLabel, workSections } from '@/lib/createdWork.mjs';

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
    <section aria-labelledby="created-work" className="mb-6 rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="created-work" className="font-serif text-xl text-[var(--text-dark)]">Created work</h2>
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
      {items.length > 0 && <div className="flex flex-wrap gap-2">
        <input type="search" aria-label="Search created work" placeholder="Search created work"
          value={search} onChange={e => { setSearch(e.target.value); setShown({}); }}
          className="w-full max-w-md rounded-lg border border-[var(--border)] bg-transparent px-3 py-2 text-sm" />
        <select aria-label="Material type" value={category} onChange={e => { setCategory(e.target.value); setShown({}); }}
          className="max-w-full rounded-lg border border-[var(--border)] bg-[var(--warm-card)] px-3 py-2 text-sm">
          <option value="">All types</option>
          {CATEGORIES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </div>}
      {message && <p role={message.error ? 'alert' : 'status'} className="text-sm text-[var(--text-dark)]">{message.text}</p>}
      {!items.length && <p className="text-sm text-[var(--text-mid)]">
        {classId ? `No created work for ${className || 'this class'} yet.` : 'No created work without a class yet.'}
      </p>}
      {!!items.length && !matching && <p className="text-sm text-[var(--text-mid)]">No work matches your search.</p>}
      {sections.map(({ id, heading, entries, hidden }) => {
        return <div key={id}>
          <h3 className="font-serif text-base text-[var(--text-dark)]">{heading}</h3>
          <ul className="mt-1 divide-y divide-[var(--border)] border-y border-[var(--border)]">
            {entries.map(item => {
              const href = workHref(item, classId);
              const date = item.week_start_date ? `${item.week_start_date}T12:00:00` : item.created_at;
              const making = item.type === 'plan' && ['approved', 'generating'].includes(item.status);
              return <li key={`${item.type}:${item.id}`} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
                <div className="min-w-0 flex-1">
                  <p className="break-words text-sm font-semibold text-[var(--text-dark)]">{item.title}</p>
                  <p className="mt-0.5 text-xs text-[var(--text-mid)]">
                    {[item.label, date ? DATE.format(new Date(date)) : null, item.version > 1 ? `Version ${item.version}` : null,
                      making || item.status === 'writing' ? 'In progress' : null].filter(Boolean).join(' · ')}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-3 text-sm">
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
            className="mt-2 text-sm font-bold underline">{moreLabel({ hidden })}</button>}
        </div>;
      })}
    </div>
  );
}
