'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { adminFetch } from '@/lib/admin';
import { plainError } from '@/lib/plainError.mjs';
import { Button, Card, Empty, ErrorNote, Loading, PageTitle, timeAgo } from '@/components/admin/AdminUI';
import { FEEDBACK_ADMIN_PATH, FEEDBACK_CHANGED, areaLine, inboxQuery, labelOf, teachesLine } from '@/lib/productFeedback.mjs';

const PILLS = {
  open: { background: '#FBF3DD', color: '#7A5B12' },
  in_progress: { background: '#E3F0EA', color: '#3E6B59' },
  resolved: { background: '#F1E9E1', color: '#6B5344' },
};
const KIND_DOTS = { problem: 'var(--coral)', idea: 'var(--teal)', question: 'var(--mustard)', praise: 'var(--sage)' };
const select = 'text-sm font-bold rounded-lg px-2 py-1.5 bg-white';

/** One teacher's message: who wrote it, what they teach, the thread, and a box to answer. */
function Message({ item, lists, onChanged }) {
  const [words, setWords] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [told, setTold] = useState('');
  const pill = PILLS[item.status] || PILLS.open;
  const teacher = item.teacher || {};

  async function act(work, done) {
    setBusy(true); setError(''); setTold('');
    try {
      await work();
      setTold(done);
      window.dispatchEvent(new Event(FEEDBACK_CHANGED));
      await onChanged();
    } catch (e) {
      setError(plainError(e, "That didn't save. Try again."));
    } finally {
      setBusy(false);
    }
  }

  const answer = () => act(async () => {
    const sent = await adminFetch(`${FEEDBACK_ADMIN_PATH}/${item.id}/reply`, { method: 'POST', body: JSON.stringify({ message: words }) });
    setWords('');
    return sent;
  }, 'Answer sent. The teacher sees it in Settings and gets it by email.');
  const mark = (status, done) => act(() => adminFetch(`${FEEDBACK_ADMIN_PATH}/${item.id}/status`, { method: 'PUT', body: JSON.stringify({ status }) }), done);

  return (
    <li className="rounded-[14px] p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2 text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: KIND_DOTS[item.kind] || 'var(--text-light)' }} aria-hidden="true" />
            {labelOf(lists.kinds, item.kind) || 'A message'}
            {item.area && <span className="font-normal" style={{ color: 'var(--text-mid)' }}>· {labelOf(lists.area_names, item.area)}</span>}
          </p>
          <p className="mt-1 text-xs" style={{ color: 'var(--text-light)' }}>
            {teacher.id
              ? <Link href={`/admin/teachers/${teacher.id}`} className="font-bold hover:underline" style={{ color: 'var(--text-mid)' }}>{teacher.name || teacher.email}</Link>
              : 'A teacher who has left'}
            {teacher.email && teacher.name ? ` · ${teacher.email}` : ''}
            {teachesLine(item) ? ` · ${teachesLine(item)}` : ''} · {timeAgo(item.created_at)}
          </p>
        </div>
        <span className="rounded-full px-2 py-0.5 text-xs font-bold" style={pill}>{labelOf(lists.statuses, item.status)}</span>
      </div>

      <p className="mt-3 whitespace-pre-wrap text-sm" style={{ color: 'var(--text-dark)' }}>{item.message}</p>
      {item.replies.map((reply, index) => (
        <div key={index} className="mt-3 rounded-lg px-3 py-2 text-sm"
          style={reply.from === 'lulia' ? { background: '#E3F0EA' } : { background: '#fff', border: '1px solid var(--border)' }}>
          <p className="text-xs font-bold" style={{ color: 'var(--text-mid)' }}>{reply.from === 'lulia' ? 'You answered' : 'The teacher wrote back'} · {timeAgo(reply.created_at)}</p>
          <p className="mt-1 whitespace-pre-wrap" style={{ color: 'var(--text-dark)' }}>{reply.message}</p>
        </div>
      ))}

      <label className="mt-4 block text-xs font-bold" style={{ color: 'var(--text-mid)' }}>
        Answer {teacher.name ? teacher.name.split(/\s+/)[0] : 'the teacher'}
        <textarea rows={2} value={words} disabled={busy || !teacher.id} onChange={(e) => setWords(e.target.value)}
          className="mt-1 block w-full rounded-lg px-3 py-2 text-sm font-normal" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }}
          placeholder="They see this in Settings and get it by email." />
      </label>
      {error && <p role="alert" className="mt-2 text-sm" style={{ color: '#9C3F29' }}>{error}</p>}
      {told && <p role="status" className="mt-2 text-sm" style={{ color: '#3E6B59' }}>{told}</p>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button tone="primary" disabled={busy || !words.trim() || !teacher.id} onClick={answer}>Send answer</Button>
        {item.status !== 'resolved'
          ? <Button tone="good" disabled={busy} onClick={() => mark('resolved', 'Marked done.')}>Mark done</Button>
          : <Button disabled={busy} onClick={() => mark('open', 'Open again.')}>Open again</Button>}
      </div>
    </li>
  );
}

/**
 * Admin > Feedback (Phase 209): what teachers sent from the Feedback card in Settings. New messages come first; the
 * strip at the top counts the unclosed ones by the part of Lulia they are about, which is where to look first.
 * Messages carry no student's name: names on a teacher's class lists are replaced before a message is stored.
 */
export default function AdminFeedback() {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState({ status: '', kind: '', area: '' });
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setData(await adminFetch(inboxQuery(filter)));
      setError('');
    } catch (e) {
      setError(plainError(e, "The feedback didn't load. Try again."));
    }
  }, [filter]);

  useEffect(() => { load(); }, [load]);

  if (!data) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  const { counts, areas, items } = data;
  const total = counts.open + counts.in_progress + counts.resolved;
  const choose = (key) => (e) => setFilter((f) => ({ ...f, [key]: e.target.value }));
  const filtered = Boolean(filter.status || filter.kind || filter.area);

  return (
    <div>
      <PageTitle title="Feedback" subtitle="What teachers sent from Settings. Answer one and the teacher sees it there and gets it by email.">
        <div className="flex flex-wrap gap-2">
          <select aria-label="Status" value={filter.status} onChange={choose('status')} className={select} style={{ border: '1px solid var(--border)' }}>
            <option value="">All ({total})</option>
            {data.statuses.map((s) => <option key={s.id} value={s.id}>{s.label} ({counts[s.id]})</option>)}
          </select>
          <select aria-label="Kind" value={filter.kind} onChange={choose('kind')} className={select} style={{ border: '1px solid var(--border)' }}>
            <option value="">Every kind</option>
            {data.kinds.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
          </select>
          <select aria-label="Part of Lulia" value={filter.area} onChange={choose('area')} className={select} style={{ border: '1px solid var(--border)' }}>
            <option value="">Every part of Lulia</option>
            {data.area_names.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
          </select>
        </div>
      </PageTitle>
      <ErrorNote>{error}</ErrorNote>

      {areas.length > 0 && (
        <Card title="Where teachers are pointing" className="mb-6">
          <p className="-mt-2 mb-3 text-xs" style={{ color: 'var(--text-light)' }}>Messages not marked done, by the part of Lulia they are about.</p>
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {areas.map((entry) => (
              <li key={entry.area}>
                <button type="button" onClick={() => setFilter({ status: '', kind: '', area: entry.area })}
                  className="w-full rounded-lg bg-white px-3 py-2 text-left hover:opacity-85" style={{ border: '1px solid var(--border)' }}>
                  <span className="flex items-baseline justify-between gap-2 text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
                    {entry.label}<span className="text-lg">{entry.total}</span>
                  </span>
                  <span className="block text-xs" style={{ color: 'var(--text-mid)' }}>{areaLine(entry)}</span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {items.length === 0 ? (
        <Card>
          <Empty>{filtered ? 'Nothing matches that.' : 'No feedback yet. Teachers send it from the Feedback card in Settings.'}</Empty>
          {filtered && <div className="text-center"><Button onClick={() => setFilter({ status: '', kind: '', area: '' })}>Show everything</Button></div>}
        </Card>
      ) : (
        <ul className="grid gap-4">
          {items.map((item) => <Message key={item.id} item={item} lists={data} onChanged={load} />)}
        </ul>
      )}
    </div>
  );
}
