'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Image from 'next/image';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { useClassContext } from '@/components/ClassContext';
import {
  FEEDBACK_PATH, askFor, dayOf, labelOf, roomLeft, sentNotice, teacherStatus, whyNotYet,
} from '@/lib/productFeedback.mjs';

const field = 'w-full rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 focus:border-orange-400 focus:outline-none';
const primary = 'rounded-xl bg-orange-600 px-4 py-2 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50';
const quiet = 'text-sm font-medium text-gray-500 underline hover:text-gray-700 disabled:opacity-50';
const TONES = {
  answered: 'bg-green-50 text-green-800',
  read: 'bg-gray-100 text-gray-600',
  sent: 'bg-orange-50 text-orange-800',
};
const SHOWN = 3;      // messages listed before "Show all"

/** One message the teacher sent, with what Lulia answered and a box to write back. */
function Thread({ item, kinds, areas, onChanged }) {
  const [writing, setWriting] = useState(false);
  const [words, setWords] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const status = teacherStatus(item);
  const about = [labelOf(kinds, item.kind), labelOf(areas, item.area)].filter(Boolean).join(' · ');

  async function send(event) {
    event.preventDefault();
    if (!words.trim()) return;
    setBusy(true); setError('');
    try {
      const sent = await apiFetch(`${FEEDBACK_PATH}/${item.id}/reply`, { method: 'POST', body: JSON.stringify({ message: words }) });
      setWords(''); setWriting(false);
      onChanged(sent.item);
    } catch (e) {
      setError(plainError(e, "Lulia couldn't send that. Your words are still in the box."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-xl border border-gray-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold text-gray-500">{[about, dayOf(item.created_at)].filter(Boolean).join(' · ')}</p>
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${TONES[status.tone]}`}>{status.label}</span>
      </div>
      <p className="mt-2 whitespace-pre-wrap text-sm text-gray-800">{item.message}</p>
      {item.replies.map((reply, index) => (
        <div key={index} className={`mt-3 rounded-xl px-3 py-2 text-sm ${reply.from === 'lulia' ? 'bg-green-50 text-gray-800' : 'bg-gray-50 text-gray-700'}`}>
          <p className="text-xs font-semibold text-gray-500">{reply.from === 'lulia' ? 'Lulia' : 'You'} · {dayOf(reply.created_at)}</p>
          <p className="mt-1 whitespace-pre-wrap">{reply.message}</p>
        </div>
      ))}
      {writing ? (
        <form onSubmit={send} className="mt-3 grid gap-2">
          <label className="grid gap-1 text-sm text-gray-700">
            <span className="sr-only">Write back</span>
            <textarea className={field} rows={3} value={words} autoFocus disabled={busy}
              onChange={(e) => setWords(e.target.value)} placeholder="Add to this message" />
          </label>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className={primary} disabled={busy || !words.trim()}>{busy ? 'Sending…' : 'Send'}</button>
            <button type="button" className={quiet} disabled={busy} onClick={() => { setWriting(false); setError(''); }}>Cancel</button>
          </div>
        </form>
      ) : (
        <button type="button" className={`${quiet} mt-3`} onClick={() => setWriting(true)}>
          {item.replies.length ? 'Write back' : 'Add to this'}
        </button>
      )}
    </li>
  );
}

/**
 * Settings > Feedback (Phase 209). A teacher says what is not working, what they wish Lulia did, asks a question or
 * says what they like; the Super Admin reads it in the console and may answer, and the answer shows here under the
 * message. A load that failed says so (decision 72): an empty list would tell a teacher that nothing they sent arrived.
 */
export default function FeedbackCard() {
  const { activeClass } = useClassContext();
  const [data, setData] = useState(null);       // null until the list has been read
  const [failed, setFailed] = useState(false);
  const [kind, setKind] = useState('');
  const [area, setArea] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [showAll, setShowAll] = useState(false);
  const section = useRef(null);
  const box = useRef(null);

  const load = useCallback(async () => {
    setFailed(false);
    try {
      setData(await apiFetch(FEEDBACK_PATH));
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // A link to /settings#feedback (the account menu, an email) lands on the card, ready to type.
  const ready = Boolean(data);
  useEffect(() => {
    if (!ready || window.location.hash !== '#feedback') return;
    section.current?.scrollIntoView({ block: 'start' });
    box.current?.focus({ preventScroll: true });
  }, [ready]);

  const items = data?.items || [];
  const reason = data ? whyNotYet({ kind, message, max: data.max_message, leftToday: data.left_today }) : '';
  const started = Boolean(kind || message.trim());

  async function send(event) {
    event.preventDefault();
    if (reason) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const sent = await apiFetch(FEEDBACK_PATH, {
        method: 'POST',
        body: JSON.stringify({ kind, area: area || null, message, class_id: activeClass?.class_id || null }),
      });
      setData((d) => ({ ...d, left_today: Math.max(0, d.left_today - 1), items: [sent.item, ...d.items] }));
      setKind(''); setArea(''); setMessage('');
      setNotice(sentNotice(sent.names_removed));
    } catch (e) {
      setError(plainError(e, "Lulia couldn't send your message. It is still in the box."));
    } finally {
      setBusy(false);
    }
  }

  function changed(item) {
    setData((d) => ({ ...d, items: [item, ...d.items.filter((other) => other.id !== item.id)] }));
  }

  return (
    <section ref={section} id="feedback" className="mb-6 scroll-mt-4 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="feedback-heading">
      <div className="mb-4 flex items-center gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-50">
          <Image src="/icons/postit.png" alt="" width={32} height={32} />
        </div>
        <div>
          <h2 id="feedback-heading" className="font-serif text-lg font-semibold text-gray-900">Feedback</h2>
          <p className="text-sm text-gray-500">
            Tell Lulia what isn&apos;t working, what you wish it did, or what you like. Every message is read.
          </p>
        </div>
      </div>

      {failed && (
        <div role="alert" className="text-sm text-gray-700">
          <p>Lulia couldn&apos;t load this just now. Anything you sent before is still saved.</p>
          <button type="button" className={`${quiet} mt-2`} onClick={load}>Try again</button>
        </div>
      )}
      {!failed && !data && <p className="text-sm text-gray-500" role="status">Loading…</p>}

      {data && (
        <form onSubmit={send} className="grid gap-3">
          <fieldset>
            <legend className="mb-2 text-sm font-semibold text-gray-700">What kind of message is it?</legend>
            <div className="flex flex-wrap gap-2">
              {data.kinds.map((k) => (
                <label key={k.id} className="cursor-pointer">
                  <input type="radio" name="feedback-kind" value={k.id} className="peer sr-only"
                    checked={kind === k.id} onChange={() => setKind(k.id)} disabled={busy} />
                  <span className="inline-block rounded-full border border-gray-200 px-3 py-1.5 text-sm font-medium text-gray-700 peer-checked:border-orange-600 peer-checked:bg-orange-600 peer-checked:text-white peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-orange-500 hover:bg-gray-50 peer-checked:hover:bg-orange-600">
                    {k.label}
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <label className="grid max-w-sm gap-1 text-sm font-semibold text-gray-700">
            Which part of Lulia? <span className="sr-only">(optional)</span>
            <select className={`${field} font-normal`} value={area} onChange={(e) => setArea(e.target.value)} disabled={busy}>
              <option value="">Not sure, or all of it</option>
              {data.areas.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-sm font-semibold text-gray-700">
            Your message
            <textarea ref={box} className={`${field} font-normal`} rows={4} value={message} disabled={busy}
              onChange={(e) => setMessage(e.target.value)} placeholder={askFor(kind)} aria-describedby="feedback-note" />
          </label>
          <p id="feedback-note" className="text-xs text-gray-500">
            Please leave out students&apos; names. Your name and email go with your message so an answer can reach you
            {activeClass ? ', along with the grade and subject of the class you have open' : ''}.
            {roomLeft(message, data.max_message) && <span className="ml-1 font-semibold">{roomLeft(message, data.max_message)} characters.</span>}
          </p>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className={primary} disabled={busy || Boolean(reason)}>{busy ? 'Sending…' : 'Send'}</button>
            {reason && (started || data.left_today <= 0) && <span className="text-sm text-gray-500">{reason}</span>}
          </div>
        </form>
      )}

      {data && items.length > 0 && (
        <div className="mt-6 border-t border-gray-100 pt-4">
          <h3 className="text-sm font-semibold text-gray-700">What you have sent</h3>
          <ul className="mt-3 grid gap-3">
            {(showAll ? items : items.slice(0, SHOWN)).map((item) => (
              <Thread key={item.id} item={item} kinds={data.kinds} areas={data.areas} onChanged={changed} />
            ))}
          </ul>
          {items.length > SHOWN && (
            <button type="button" className={`${quiet} mt-3`} onClick={() => setShowAll((all) => !all)}>
              {showAll ? 'Show fewer' : `Show all ${items.length}`}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
