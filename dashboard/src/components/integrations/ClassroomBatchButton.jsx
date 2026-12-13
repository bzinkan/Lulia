'use client';

import GoogleIcon from '@/components/GoogleIcon';
import { useEffect, useRef, useState } from 'react';
import { CheckCircle, ExternalLink, Loader2 } from 'lucide-react';
import { DraftReview, LinkCourse } from './ClassroomDraftButton';
import { connectAndReturn, googleJson, googleRequest, takeResume } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';
import { batchRows, batchSummary, firstTicks, sendEach, sendable } from '@/lib/classroomBatch.mjs';

const small = 'inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50';
const field = 'w-full rounded-lg px-2 py-1.5 text-[13px] disabled:opacity-60';
const fieldStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };

/**
 * Send several to Classroom (Phase 125): the pack's student materials, each as its own private
 * draft in one course. Hidden until the pack has two to send, or when Classroom is switched off.
 */
export default function ClassroomBatchButton({ items, classroom, labelFor, preferredClassId }) {
  const [opened, setOpened] = useState(null);
  const [connecting, setConnecting] = useState(false);
  const ids = sendable(items).map((item) => item.assignment_id).join(',');

  // Back from Google's permission page: open the window that asked for it, as it was left.
  useEffect(() => {
    if (!ids || !classroom?.connected) return;
    const here = ids.split(',');
    const back = takeResume((r) => r?.type === 'classroom_batch' && Array.isArray(r.ids) && r.ids.some((id) => here.includes(id)));
    if (back) setOpened({ course: back.course || '', ticked: back.ticked || null });
  }, [ids, classroom?.connected]);

  if (!classroom?.enabled || ids.split(',').length < 2) return null;

  function press() {
    if (classroom.connected) { setOpened({ course: '', ticked: null }); return; }
    setConnecting(true);
    connectAndReturn('classroom', { resume: { type: 'classroom_batch', ids: ids.split(',') } }).catch(() => setConnecting(false));
  }

  return (
    <>
      <button type="button" onClick={press} disabled={connecting} className={small}
        style={{ background: 'white', color: 'var(--coral)', border: '1px solid var(--coral)' }}>
        <GoogleIcon product="classroom" size={18} /> {connecting ? 'Opening Google…' : 'Send several to Classroom'}
      </button>
      {opened && <BatchWindow preferredClassId={preferredClassId} items={items} classroom={classroom} labelFor={labelFor} start={opened} onClose={() => setOpened(null)} />}
    </>
  );
}

function BatchWindow({ items, classroom, labelFor, start, onClose, preferredClassId }) {
  const dialog = useRef(null);
  const live = useRef(true);
  const stop = useRef(false);
  // The pack as it was when the window opened; a pack still being built keeps adding to it.
  const [list] = useState(() => sendable(items));
  const [choices, setChoices] = useState(null);
  const [activeCourses, setActiveCourses] = useState(null);
  const [course, setCourse] = useState(start.course);
  const [ticked, setTicked] = useState(start.ticked);
  const [titles, setTitles] = useState({});
  const [attach, setAttach] = useState({});
  const [results, setResults] = useState({});
  const [sending, setSending] = useState(null);
  const [stopping, setStopping] = useState(false);
  const [summary, setSummary] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(null);
  const [needsWrite, setNeedsWrite] = useState(!classroom.can_write);

  const query = new URLSearchParams(list.map(item => ['assignment_id', item.assignment_id]));
  if (preferredClassId) query.set('class_id', preferredClassId);
  const path = `/classroom/drafts?${query}`;
  const courses = choices?.courses || [];
  const chosen = courses.find((item) => item.id === course) || (courses.length === 1 ? courses[0] : null);
  const to = chosen?.id || '';
  const rows = choices ? batchRows(list, choices, to).map((row) => ({ ...row, ...(results[`${to}:${row.id}`] || {}) })) : [];
  const open = rows.filter((row) => row.state === 'ready' || row.state === 'failed');
  const wanted = ticked ?? firstTicks(rows);
  const picked = open.filter((row) => wanted.includes(row.id));
  const titleOf = (row) => titles[row.id] ?? row.title.slice(0, 200);
  const attachmentOf = (row) => attach[row.id] ?? row.attachments[0]?.type;
  const untitled = picked.some((row) => !titleOf(row).trim());

  async function load(signal) {
    const read = await googleRequest(path, signal ? { signal } : undefined);
    if (live.current && !signal?.aborted) { setChoices(read); setError(''); }
    return read;
  }

  useEffect(() => {
    live.current = true;
    dialog.current.showModal();
    const controller = new AbortController();
    load(controller.signal).catch((cause) => {
      if (!controller.signal.aborted) setError(integrationError(cause).message);
    });
    return () => { live.current = false; controller.abort(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // A class with no linked course: offer the teacher's active ones to link.
  const unlinked = Boolean(choices && !courses.length && choices.class_id);
  useEffect(() => {
    if (!unlinked || activeCourses) return;
    googleRequest('/classroom/courses')
      .then((result) => { if (live.current) setActiveCourses(result.courses || []); })
      .catch((cause) => { if (live.current) setError(integrationError(cause).message); });
  }, [unlinked, activeCourses]);

  async function linkCourse(pick) {
    setBusy(true); setError('');
    try {
      await googleJson('/classroom/sources', 'PUT', { class_id: choices.class_id, external_id: pick });
      await load();
      setCourse(pick);
    } catch (cause) {
      setError(integrationError(cause).message);
    } finally {
      if (live.current) setBusy(false);
    }
  }

  async function allowDrafts() {
    setBusy(true); setError('');
    try {
      await connectAndReturn('classroom', {
        write: true,
        resume: { type: 'classroom_batch', ids: list.map((item) => item.assignment_id), course: to, ticked: picked.map((row) => row.id) },
      });
    } catch (cause) {
      setError(integrationError(cause).message);
      setBusy(false);
    }
  }

  async function send(event) {
    event.preventDefault();
    if (sending || busy || !to || !picked.length || untitled) return;
    const batch = picked.map((row) => ({ id: row.id, title: titleOf(row).trim(), attachment: attachmentOf(row), version: row.version }));
    stop.current = false;
    setStopping(false); setSummary(''); setError('');
    // What was asked for stays ticked: one that fails can be sent again, the rest stay as they are.
    setTicked(batch.map((row) => row.id));
    setSending({ total: batch.length, at: 0 });
    const done = await sendEach(batch, {
      send: (row) => googleJson(`/classroom/drafts/${encodeURIComponent(row.id)}`, 'POST', {
        course_id: to, title: row.title, attachment: row.attachment, version: row.version,
      }),
      readError: integrationError,
      report: (id, result) => {
        if (!live.current) return;
        setResults((prev) => ({ ...prev, [`${to}:${id}`]: result }));
        if (result.state === 'sending') setSending((prev) => (prev ? { ...prev, at: prev.at + 1 } : prev));
      },
      stopped: () => stop.current || !live.current,
    });
    if (!live.current) return;
    setSending(null);
    setSummary(batchSummary(done, batch.length));
    if (Object.values(done).some((result) => result.code === 'classroom_write_required')) setNeedsWrite(true);
  }

  function toggle(id) {
    setTicked(wanted.includes(id) ? wanted.filter((item) => item !== id) : [...wanted, id]);
  }

  // A draft Google never confirmed is settled in its own window, then this list is read again.
  async function checked() {
    const row = checking;
    setChecking(null);
    setResults((prev) => { const { [`${to}:${row.id}`]: gone, ...rest } = prev; return rest; });
    await load().catch((cause) => { if (live.current) setError(integrationError(cause).message); });
  }

  const allTicked = open.length > 0 && picked.length === open.length;
  const locked = Boolean(sending) || busy;

  return (
    <>
      <dialog ref={dialog} aria-labelledby="classroom-batch-title" onClose={onClose}
        onCancel={(event) => { if (sending) event.preventDefault(); }}
        className="w-[min(94vw,44rem)] overflow-hidden rounded-2xl p-0 backdrop:bg-stone-950/50"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
        <form onSubmit={send} className="flex max-h-[88vh] flex-col">
          <div className="min-h-0 flex-1 overflow-y-auto p-6 pb-4">
            <h2 id="classroom-batch-title" className="flex items-center gap-2 font-serif text-[22px]"><GoogleIcon product="classroom" size={28} /> Send to Google Classroom</h2>
            <p className="mt-1 text-[13px]" style={{ color: 'var(--text-mid)' }}>
              Each one becomes its own private draft. Students see nothing until you assign it in Classroom.
            </p>

            {!choices && !error && (
              <p role="status" className="mt-4 flex items-center gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
                <Loader2 className="w-4 h-4 animate-spin" /> Looking at your sheets and courses…
              </p>
            )}
            {error && <p role="alert" className="mt-4 text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}

            {choices && (
              <>
                {courses.length > 0 ? (
                  <label className="mt-4 block text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
                    Destination course
                    <select className={`mt-1 ${field} text-[14px] font-normal`} style={fieldStyle} value={to} required disabled={locked}
                      onChange={(event) => { setCourse(event.target.value); setTicked(null); setSummary(''); }}>
                      <option value="">Choose a course</option>
                      {courses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                  </label>
                ) : unlinked ? (
                  <div className="mt-4"><LinkCourse courses={activeCourses} busy={busy} onLink={linkCourse} /></div>
                ) : (
                  <p className="mt-4 text-[13px]">These are not in a class yet, so there is no Classroom course to send them to.</p>
                )}

                {open.length > 1 && (
                  <label className="mt-4 flex items-center gap-2 text-[13px] font-bold">
                    <input type="checkbox" checked={allTicked} disabled={locked}
                      onChange={() => setTicked(allTicked ? [] : open.map((row) => row.id))} />
                    Select all {open.length}
                  </label>
                )}
                <ul className="mt-2 space-y-2" aria-label="Materials to send">
                  {rows.map((row) => (
                    <BatchRow key={row.id} row={row} label={labelFor(row.template)} ticked={picked.some((item) => item.id === row.id)}
                      locked={locked} title={titleOf(row)} attachment={attachmentOf(row)}
                      onToggle={() => toggle(row.id)} onTitle={(value) => setTitles((prev) => ({ ...prev, [row.id]: value }))}
                      onAttachment={(value) => setAttach((prev) => ({ ...prev, [row.id]: value }))} onCheck={() => setChecking(row)} />
                  ))}
                </ul>
                {needsWrite && <p className="mt-3 text-[13px]">Classroom asks for assignment access before Lulia can create your first drafts.</p>}
              </>
            )}
          </div>
          <div className="px-6 py-4" style={{ borderTop: '1px solid var(--border)' }}>
            <p role="status" aria-live="polite" className={`text-[13.5px] font-semibold ${sending || summary ? 'mb-3' : ''}`}>
              {sending ? (stopping ? 'Stopping after this one…' : `Sending ${Math.max(1, sending.at)} of ${sending.total}…`) : summary}
            </p>

            <div className="flex flex-wrap items-center justify-end gap-2">
              {!sending && allowedGoogleUrl(chosen?.url) && rows.some((row) => row.state === 'sent') && (
                <a href={allowedGoogleUrl(chosen.url)} target="_blank" rel="noreferrer"
                  className="mr-auto inline-flex items-center gap-1 text-[13px] font-bold underline">
                  <GoogleIcon product="classroom" size={16} /> Open the course in Classroom <ExternalLink className="w-3.5 h-3.5" aria-hidden />
                </a>
              )}
              {sending ? (
                <button type="button" disabled={stopping} onClick={() => { stop.current = true; setStopping(true); }}
                  className="action-secondary rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50">Stop after this one</button>
              ) : (
                <button type="button" onClick={onClose} className="action-secondary rounded-xl px-4 py-2.5 text-sm font-bold">{summary ? 'Done' : 'Close'}</button>
              )}
              {choices && (needsWrite ? (
                <button type="button" onClick={allowDrafts} disabled={locked || !to || !picked.length}
                  className="action-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50"><GoogleIcon product="classroom" size={18} onColor /> Allow Classroom drafts</button>
              ) : (sending || picked.length > 0 || !summary) && (
                <button type="submit" disabled={locked || !to || !picked.length || untitled}
                  className="action-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50">
                  {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <GoogleIcon product="classroom" size={18} onColor />}
                  {sending ? 'Sending…' : `Create ${picked.length || ''} draft${picked.length === 1 ? '' : 's'}`.replace('  ', ' ')}
                </button>
              ))}
            </div>
          </div>
        </form>
      </dialog>
      {checking && (
        <DraftReview assignmentId={checking.id} initialTitle={titleOf(checking)} classroom={classroom}
          preferredClassId={preferredClassId} initialCourse={to} uncertain onClose={checked} />
      )}
    </>
  );
}

function BatchRow({ row, label, ticked, locked, title, attachment, onToggle, onTitle, onAttachment, onCheck }) {
  const open = row.state === 'ready' || row.state === 'failed';
  const url = allowedGoogleUrl(row.url);
  return (
    <li className="flex items-start gap-3 rounded-xl px-3 py-2.5" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
      <input type="checkbox" className="mt-1" checked={open && ticked} disabled={!open || locked} onChange={onToggle}
        aria-label={`Send ${row.day ? `${row.day}: ` : ''}${title}`} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>
            {[row.day, label].filter(Boolean).join(' · ')}
          </span>
          {row.state === 'sending' && (
            <span className="inline-flex items-center gap-1 text-[12px]"><Loader2 className="w-3.5 h-3.5 animate-spin" /> Sending…</span>
          )}
          {row.state === 'sent' && (
            <span className="inline-flex items-center gap-1.5 text-[12px] font-bold" style={{ color: 'var(--green-text, #15803D)' }}>
              <CheckCircle className="w-3.5 h-3.5" aria-hidden /> In Classroom
              {url && (
                <a href={url} target="_blank" rel="noreferrer" className="underline" style={{ color: 'var(--text-dark)' }}
                  aria-label={`Open ${title} in Classroom`}>Open</a>
              )}
            </span>
          )}
          {row.state === 'check' && (
            <button type="button" disabled={locked} onClick={onCheck} className="rounded-lg px-2 py-1 text-[12px] font-bold disabled:opacity-50"
              style={{ background: 'white', border: '1px solid var(--border)' }}>Check this one</button>
          )}
        </div>
        {open && ticked ? (
          <div className="mt-1.5 flex flex-wrap gap-2">
            <input className={`${field} min-w-[12rem] flex-1`} style={fieldStyle} value={title} maxLength={200} disabled={locked} required
              onKeyDown={(event) => { if (event.key === 'Enter') event.preventDefault(); }}
              onChange={(event) => onTitle(event.target.value)} aria-label={`Title in Classroom for ${row.title}`} />
            {row.attachments.length > 1 ? (
              <select className={`${field} basis-[17.5rem]`} style={fieldStyle} value={attachment} disabled={locked}
                onChange={(event) => onAttachment(event.target.value)} aria-label={`Attachment for ${row.title}`}>
                {row.attachments.map((item) => <option key={item.type} value={item.type}>{item.label}</option>)}
              </select>
            ) : (
              <span className="self-center text-[12px]" style={{ color: 'var(--text-mid)' }}>{row.attachments[0]?.label}</span>
            )}
          </div>
        ) : (
          <p className="mt-0.5 text-[14px]">{title}</p>
        )}
        {row.state === 'check' && (
          <p className="mt-1 text-[12px]" style={{ color: '#92400E' }}>Google did not confirm this one. Check it before sending it again.</p>
        )}
        {row.why && <p className="mt-1 text-[12px]" style={{ color: row.state === 'failed' ? '#B91C1C' : 'var(--text-mid)' }}>{row.why}</p>}
      </div>
    </li>
  );
}
