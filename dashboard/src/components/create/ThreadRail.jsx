'use client';
import { useEffect, useRef, useState } from 'react';
import { MessageSquare, Search, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';

const month = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' });
const day = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });

function fetchThreads(scope, limit, signal, query = '', cursor = '') {
  const params = new URLSearchParams({ limit: String(limit) });
  if (scope !== 'all') params.set('class_id', scope);
  if (query) params.set('q', query);
  if (cursor) params.set('cursor', cursor);
  return apiFetch(`/api/v1/create/threads?${params}`, { signal });
}

function ThreadRow({ thread, activeId, onSelect, classes, disabled }) {
  const className = thread.class_name || classes.find(c => c.class_id === thread.class_id)?.name
    || (thread.class_id ? 'Archived class' : 'No class');
  const count = thread.artifact_count || 0;
  return (
    <button type="button" className="cw-thread-row" aria-current={thread.thread_id === activeId || undefined}
      disabled={disabled} onClick={() => onSelect(thread.thread_id)}>
      <MessageSquare size={15} aria-hidden="true" />
      <span><strong>{thread.title || 'Untitled thread'}</strong>
        <small>{className} · {day.format(new Date(thread.updated_at))} · {count ? `${count} sheet${count === 1 ? '' : 's'}` : 'No sheet'}</small>
      </span>
    </button>
  );
}

function HistoryResults({ scope, query, ...rowProps }) {
  const [rows, setRows] = useState([]);
  const [cursor, setCursor] = useState(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const request = useRef(null);

  async function loadPage(after) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setFailed(false);
    try {
      const data = await fetchThreads(scope, 30, controller.signal, query, after);
      if (controller.signal.aborted) return;
      setRows(previous => after ? [...previous, ...data.threads.filter(t => !previous.some(p => p.thread_id === t.thread_id))] : data.threads);
      setCursor(data.next_cursor || null);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  // The keyed results unmount on a class/title change. Delay typing requests only.
  useEffect(() => {
    const timer = setTimeout(() => loadPage(null), query ? 180 : 0);
    return () => { clearTimeout(timer); request.current?.abort(); };
  }, [scope, query]); // eslint-disable-line react-hooks/exhaustive-deps

  const groups = new Map();
  for (const thread of rows) {
    const label = month.format(new Date(thread.updated_at));
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(thread);
  }
  return (
    <div className="cw-history-results" aria-busy={loading}>
      {[...groups].map(([label, threads]) => (
        <section key={label}><h3>{label}</h3>
          {threads.map(t => <ThreadRow key={t.thread_id} thread={t} {...rowProps} />)}
        </section>
      ))}
      {loading && <p role="status">Loading threads…</p>}
      {failed && <p role="alert">Couldn’t load threads. <button type="button" className="cw-link" onClick={() => loadPage(cursor)}>Try again</button></p>}
      {!failed && !loading && !rows.length && <p role="status">{query ? 'No matching threads. Try another title or class.' : 'No threads here yet.'}</p>}
      {!failed && !loading && cursor && <button type="button" className="cw-button" onClick={() => loadPage(cursor)}>Load older threads</button>}
    </div>
  );
}

function HistoryDrawer({ currentScope, onClose, studio, ...rowProps }) {
  const dialog = useRef(null);
  const [scope, setScope] = useState(currentScope);
  const [query, setQuery] = useState('');
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => { if (node.open) node.close(); };
  }, []);
  function close() { dialog.current.close(); }
  return (
    <dialog ref={dialog} className="cw-history-dialog" aria-labelledby="cw-history-title"
      onKeyDownCapture={e => { if (e.key === 'Escape') { e.preventDefault(); close(); } }}
      onClose={() => { if (!dialog.current?.open) onClose(); }}
      onClick={e => { if (e.target === dialog.current) { const b = dialog.current.getBoundingClientRect(); if (e.clientX < b.left || e.clientX >= b.right) close(); } }}>
      <header><h2 id="cw-history-title">Thread history</h2>
        <button type="button" className="cw-button" aria-label="Close thread history" onClick={close}><X size={18} /></button>
      </header>
      <div className="cw-history-tools">
        <label>Search threads<span className="cw-search"><Search size={16} aria-hidden="true" /><input type="search" maxLength={300} autoFocus placeholder="Search by title" value={query} onChange={e => setQuery(e.target.value)} /></span></label>
        <label>{studio ? 'Period' : 'Class'}<select value={scope} onChange={e => setScope(e.target.value)}>
          <option value="all">{studio ? 'All Studio periods' : 'All classes'}</option>
          {rowProps.classes.map(c => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
          {!studio && currentScope !== 'none' && !rowProps.classes.some(c => c.class_id === currentScope) && <option value={currentScope}>Archived class</option>}
          {!studio && <option value="none">No class</option>}
        </select></label>
      </div>
      <HistoryResults key={JSON.stringify([scope, query.trim()])} scope={scope} query={query.trim()} {...rowProps}
        onSelect={id => { close(); rowProps.onSelect(id); }} />
    </dialog>
  );
}

export default function ThreadRail({ scope, revision, compact, ...rowProps }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [drawer, setDrawer] = useState(false);
  const opener = useRef(null);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setFailed(false);
    fetchThreads(scope, 3, controller.signal).then(data => {
      if (!controller.signal.aborted) setRows(data.threads || []);
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [scope, revision, retry]);

  return (
    <section className="cw-panel cw-recents">
      <div className="cw-recent-head"><h2>Recent threads</h2>
        <button type="button" ref={opener} className="cw-link" aria-haspopup="dialog" disabled={rowProps.disabled}
          onClick={() => setDrawer(true)}>View all threads</button>
      </div>
      {!compact && <div className="cw-recent-list">
        {loading ? <p role="status">Loading threads…</p> : failed ? <p>Couldn’t load recent threads. <button type="button" className="cw-link" onClick={() => setRetry(n => n + 1)}>Try again</button></p>
          : rows.length ? rows.map(t => <ThreadRow key={t.thread_id} thread={t} {...rowProps} />)
          : <p>No threads in this class yet.</p>}
      </div>}
      {drawer && <HistoryDrawer currentScope={scope} {...rowProps} onClose={() => { setDrawer(false); opener.current?.focus(); }} />}
    </section>
  );
}
