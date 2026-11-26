'use client';

import { useEffect, useState } from 'react';
import { googleRequest } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';

export default function GoogleRecommendations({ classId, onAddToNextWeek, disabled = false }) {
  const [items, setItems] = useState([]);
  const [busyId, setBusyId] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    setNotice('');
    if (!classId) return;
    const controller = new AbortController();
    googleRequest('/recommendations?' + new URLSearchParams({ class_id: classId }), { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) setItems(result.recommendations || []);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [classId]);

  // A Classroom results card on a sheet sent from Lulia: make the reteach, then open it on Create.
  async function reteach(id) {
    setBusyId(id);
    setNotice('');
    try {
      const made = await googleRequest('/recommendations/' + encodeURIComponent(id) + '/reteach', { method: 'POST' });
      if (made.thread_id) window.location.assign('/create?thread=' + encodeURIComponent(made.thread_id));
      else setNotice('The reteach is being made. Find it on Create.');
    } catch (error) {
      setNotice(integrationError(error).message);
    } finally {
      setBusyId('');
    }
  }

  async function dismiss(id) {
    setBusyId(id);
    setNotice('');
    try {
      await googleRequest('/recommendations/' + encodeURIComponent(id), { method: 'DELETE' });
      setItems((current) => current.filter((item) => item.id !== id));
    } catch (error) {
      setNotice(integrationError(error).message);
    } finally {
      setBusyId('');
    }
  }

  const classItems = items.filter((item) => item.class_id === classId);
  if (!classItems.length) return null;
  return (
    <section className="rounded-card border border-stone-200 bg-white p-5" aria-label="Google recommendations">
      <h2 className="font-serif text-lg text-stone-900">From your connected sources</h2>
      {notice && <p role="status" className="mt-2 text-sm text-stone-700">{notice}</p>}
      <ul className="mt-3 grid gap-3 sm:grid-cols-2">
        {classItems.map((item) => {
          const url = allowedGoogleUrl(item.url);
          return (
            <li key={item.id} className="rounded-xl border border-stone-200 p-4 text-sm text-stone-700">
              <p className="text-xs font-semibold text-stone-500">{item.provider === 'drive' ? 'Google Drive' : 'Google Classroom'}{item.stale ? ' · Last available check' : ''}</p>
              <h3 className="mt-1 font-semibold text-stone-900">{item.title}</h3>
              <p className="mt-1">{item.detail}</p>
              <div className="mt-3 flex flex-wrap gap-4">
                {item.kind === 'reteach' && item.counts?.assignment_id && (item.counts.reteach_thread_id
                  ? <a className="font-semibold underline" href={'/create?thread=' + encodeURIComponent(item.counts.reteach_thread_id)}>Open the reteach</a>
                  : <button type="button" disabled={Boolean(busyId)} className="font-semibold underline disabled:opacity-50" onClick={() => reteach(item.id)}>
                    {busyId === item.id ? 'Starting…' : 'Make a reteach'}
                  </button>)}
                {item.kind === 'calendar' && item.source_id && (
                  <a className="font-semibold underline" href={'/calendar?drive_calendar=' + encodeURIComponent(item.source_id)}>Review days off</a>
                )}
                {url && <a className="underline" href={url} target="_blank" rel="noreferrer">Open source</a>}
                {item.planner_note && <button type="button" disabled={disabled} className="font-semibold underline disabled:opacity-50" onClick={() => {
                  const ok = onAddToNextWeek(item.planner_note);
                  setNotice(ok === false ? 'Make some room in your Next Week note, then try again.' : 'Added to your Next Week note for review.');
                }}>Use in Next Week</button>}
                <button type="button" disabled={Boolean(busyId)} className="underline disabled:opacity-50" onClick={() => dismiss(item.id)}>Dismiss</button>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
