'use client';

import { Suspense, useEffect, useId, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { ArrowLeft, ChevronRight, X, ZoomIn } from 'lucide-react';
import Link from 'next/link';
import Image from 'next/image';
import styles from './Library.module.css';
import { apiFetch } from '@/lib/api';
import { previewCandidate, watchSamples } from '@/lib/materialPreviews.mjs';
import { CATEGORIES, PAGE_SIZE, moreLabel, unitFolders, workSections } from '@/lib/createdWork.mjs';

const MATERIAL_ART = {
  'Teacher guide': 'book.png', 'Study guide': 'book.png', 'Warm-up': 'lightbulb.png', Quiz: 'clipboard.png',
  'Exit ticket': 'postit.png', Reteach: 'reteach.svg', 'Student slides': 'interactive.png',
  print: 'document.png', slides: 'chalkboard.svg', plans: 'planner.png', activities: 'interactive.png', games: 'gamepad.png',
};

const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });
const deletePaths = { assignment: '/assignments', plan: '/library/work/plans', game: '/class-games' };

function workHref(item, classId, folder) {
  if (item.type === 'game') return `/games/${item.id}`;
  if (item.type === 'plan') {
    return item.duration_type === 'week' && item.week_start_date
      ? `/next-week?${new URLSearchParams({ week: item.week_start_date, plan: item.id })}` : null;
  }
  if (item.category === 'activities' && /^https?:\/\//i.test(item.activity_url || '')) return item.activity_url;
  const source = { from: 'library', ...(classId && { class: classId }), ...(folder && { unit: folder.id }) };
  return `/assignments/${item.id}?${new URLSearchParams(source)}`;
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
      {(scope || allowUnfiled) && <Suspense fallback={null}>
        <WorkList key={scope || 'unfiled'} classId={scope} className={className} />
      </Suspense>}
    </section>
  );
}

function Folders({ folders, category }) {
  const showAll = !category && !folders.some(folder => folder.count);
  const visible = folders.filter(folder => folder.count || (!category && folder.current));
  const empty = folders.filter(folder => !folder.count && !folder.current);
  function grid(entries, label) {
    return <ul className={styles.folders} aria-label={label}>
      {entries.map(({ id, title, count, current }) => (
        <li key={id}>
          <Link href={`/library?unit=${encodeURIComponent(id)}`} prefetch={false}
            className={styles.folder} data-current={current || undefined}>
            <Image src="/icons/classes.png" width={48} height={48} alt="" />
            <span>
              <strong>{title}</strong>
              <span className={styles.folderInfo}>
                {count} {count === 1 ? 'item' : 'items'}
                {current && <span>Current unit</span>}
              </span>
            </span>
            <ChevronRight size={17} aria-hidden />
          </Link>
        </li>
      ))}
    </ul>;
  }
  return <>
    {showAll ? grid(folders, 'Unit folders') : visible.length > 0 && grid(visible, 'Unit folders')}
    {!showAll && !category && empty.length > 0 && <details className={styles.emptyFolders}>
      <summary>Empty unit folders ({empty.length})</summary>
      {grid(empty, 'Empty unit folders')}
    </details>}
  </>;
}

function SampleTable({ table }) {
  return <table>
    <thead><tr>{table[0].map((value, i) => <th scope="col" key={i}>{value}</th>)}</tr></thead>
    <tbody>{table.slice(1).map((cells, r) => <tr key={r}>
      {cells.map((value, c) => <td key={c}>{value}</td>)}
    </tr>)}</tbody>
  </table>;
}

function MaterialSample({ item, sample, href }) {
  const dialog = useRef(null);
  const heading = useId();
  const [viewing, setViewing] = useState(false);
  useEffect(() => {
    if (viewing && !dialog.current.open) dialog.current.showModal();
  }, [viewing]);
  const picture = sample.image
    ? <Image src={sample.image} unoptimized width={480} height={240} alt={sample.alt} />
    : sample.table ? <SampleTable table={sample.table} /> : null;
  return <>
    <button type="button" className={styles.sampleButton} aria-label={'Preview ' + item.title}
      aria-haspopup="dialog" onClick={() => setViewing(true)}>
      <span className={styles.samplePaper} data-teaching={sample.bullets ? true : undefined} aria-hidden="true">
        {sample.bullets
          ? <span className={styles.miniSlide}>
              <strong>{sample.prompt}</strong>
              {sample.bullets.map((line, i) => <span key={i}>{line}</span>)}
            </span>
          : sample.table
          ? <span className={styles.miniTable} style={{ gridTemplateColumns: 'repeat(' + sample.table[0].length + ', minmax(0,1fr))' }}>
              {sample.table.flat().map((cell, i) => <span key={i} data-heading={i < sample.table[0].length || undefined}>{cell}</span>)}
            </span>
          : picture || <span className={styles.sampleText}>{sample.prompt}</span>}
      </span>
      <span className={styles.peek}><ZoomIn size={13} aria-hidden />Preview</span>
    </button>
    <dialog ref={dialog} className={styles.sampleDialog} aria-labelledby={heading}
      onClose={() => setViewing(false)}>
      {viewing && <>
        <div className={styles.sampleHead}>
          <div>
            <p>{item.label}{item.version > 1 ? ' · Version ' + item.version : ''}</p>
            <h3 id={heading}>{item.title}</h3>
          </div>
          <form method="dialog"><button type="submit" aria-label="Close preview"><X size={22} aria-hidden /></button></form>
        </div>
        <div className={styles.sampleBody}>
          {sample.bullets ? <>
            <h4>First teaching slide</h4>
            <div className={styles.teachingSlide}>
              <h5>{sample.prompt}</h5>
              <ul>{sample.bullets.map((line, i) => <li key={i}>{line}</li>)}</ul>
            </div>
          </> : <>
            <h4>First student question</h4>
            <p>{sample.prompt}</p>
          </>}
          {picture}
        </div>
        <div className={styles.sampleFoot}>
          <span>Open the material for the full layout and directions.</span>
          <Link prefetch={false} href={href} onClick={() => dialog.current.close()}>Open material <ChevronRight size={16} aria-hidden /></Link>
        </div>
      </>}
    </dialog>
  </>;
}

function WorkList({ classId, className }) {
  const params = useSearchParams();
  const [units, setUnits] = useState([]);
  const [items, setItems] = useState(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [shown, setShown] = useState({});
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);
  const groups = useRef(null);
  const previewView = params.toString();
  const [samples, setSamples] = useState({});
  // WorkList is keyed by scope. Abort old reads on every view change, including search and pagination.
  useEffect(() => watchSamples(groups.current, classId, apiFetch, batch => {
    setSamples(previous => ({ ...previous, ...batch }));
  }), [classId, items, units, search, category, shown, previewView]);
  useEffect(() => {
    const controller = new AbortController();
    const query = classId ? `?${new URLSearchParams({ class_id: classId })}` : '';
    apiFetch(`/api/v1/library/work${query}`, { signal: controller.signal, cache: 'no-store' })
      .then(result => {
        if (controller.signal.aborted) return;
        setUnits(result.units || []);
        setItems(result.items);
      })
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

  const hasUnits = Boolean(classId && units.length);
  const { folders, work } = hasUnits ? unitFolders(units, items, category) : { folders: [], work: items };
  const recent = params.get('view') === 'recent';
  const byUnit = hasUnits && !recent && params.get('view') !== 'all';
  const folder = byUnit && folders.find(f => f.id === params.get('unit'));
  const browsing = byUnit && !folder && !search.trim();
  const { matching, sections } = browsing
    ? { matching: folders.some(f => f.count) }
    : workSections(work, { category, search, shown, folder, recent });
  function clearFilters() {
    setSearch('');
    setCategory('');
    setShown({});
  }
  return (
    <div className="mt-3 space-y-4">
      {(items.length > 0 || hasUnits) && <div className={styles.toolbar}>
        <nav className={styles.views} aria-label="Created work views">
          {hasUnits && <Link href="/library" aria-current={byUnit ? 'page' : undefined} onClick={clearFilters}>By unit</Link>}
          <Link href="/library?view=recent" aria-current={recent ? 'page' : undefined} onClick={clearFilters}>Recently created</Link>
          <Link href="/library?view=all" aria-current={!byUnit && !recent ? 'page' : undefined} onClick={clearFilters}>All materials</Link>
        </nav>
        <div className={styles.filters}>
          <input type="search" aria-label="Search created work" placeholder={folder ? 'Search this folder' : hasUnits ? 'Search all folders' : 'Search created work'}
            value={search} onChange={e => { setSearch(e.target.value); setShown({}); }} />
          <select aria-label="Material type" value={category} onChange={e => { setCategory(e.target.value); setShown({}); }}>
            <option value="">All types</option>
            {CATEGORIES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </div>
      </div>}
      {folder && <div className={styles.folderHead}>
        <Link href="/library" onClick={clearFilters}><ArrowLeft size={16} aria-hidden />All folders</Link>
        <h3>{folder.title}</h3>
      </div>}
      {browsing && !category && <p className={styles.hint}>Lulia automatically organizes your work by curriculum unit.</p>}
      {classId && !hasUnits && <p className={styles.hint}>
        Add units in <Link href="/curriculum" className="font-semibold underline">Curriculum</Link> and Lulia will organize this class’s work into folders.
      </p>}
      {folder?.id === 'unassigned' && <p className={styles.hint}>Lulia couldn’t match this work to a single unit.</p>}
      {byUnit && !folder && search.trim() && <p role="status" className={styles.hint}>Searching all folders</p>}
      {message && <p role={message.error ? 'alert' : 'status'} className="text-sm text-[var(--text-dark)]">{message.text}</p>}
      {!items.length && !folder && <p className={styles.empty}>
        {classId ? `No created work for ${className || 'this class'} yet.` : 'No created work without a class yet.'}
      </p>}
      {!matching && (items.length > 0 || folder) && <p className={styles.empty} role="status">
        {category || search.trim() ? <>No matching work. <button type="button" className="underline" onClick={clearFilters}>Clear filters</button></>
          : 'No work in this unit yet.'}
      </p>}
      {browsing ? <Folders folders={folders} category={category} /> : <div ref={groups} className={styles.groups}>
        {sections.map(({ id, heading, entries, hidden }) => (
          <section key={id} data-kind={id} className={styles.group}>
            <div className={styles.groupHead}>
              <h3>{heading}</h3><span>{entries.length + hidden} {entries.length + hidden === 1 ? 'item' : 'items'}</span>
            </div>
            <ul className={styles.rows}>
              {entries.map(item => {
                const href = workHref(item, classId, folder);
                const date = item.week_start_date ? `${item.week_start_date}T12:00:00` : item.created_at;
                const making = item.type === 'plan' && ['approved', 'generating'].includes(item.status);
                const candidate = previewCandidate(item);
                const sample = candidate && samples[item.id];
                const loadSample = candidate && sample === undefined;
                return <li key={`${item.type}:${item.id}`} className={styles.row}
                  data-sample-id={loadSample ? item.id : undefined}
                  data-sample-version={loadSample ? item.version : undefined}>
                  {sample ? <MaterialSample item={item} sample={sample} href={href} />
                    : <span className={styles.materialArt} data-category={item.category}>
                      <Image src={`/icons/${MATERIAL_ART[item.label] || MATERIAL_ART[item.category] || 'document.png'}`} width={42} height={42} alt="" />
                    </span>}
                  <div className="min-w-0 flex-1">
                    <p className="break-words text-sm font-semibold text-[var(--text-dark)]">{item.title}</p>
                    <p className="mt-0.5 text-xs text-[var(--text-mid)]">
                      {[item.label, date ? DATE.format(new Date(date)) : null, item.version > 1 ? `Version ${item.version}` : null,
                        making || item.status === 'writing' ? 'In progress' : null].filter(Boolean).join(' · ')}
                    </p>
                    {!folder && item.folder && <p className={styles.unitLabel}>{item.folder.title}</p>}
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
      </div>}
    </div>
  );
}
