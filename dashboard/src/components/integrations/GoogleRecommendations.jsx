'use client';

import GoogleIcon from '@/components/GoogleIcon';
import { useEffect, useState } from 'react';
import { googleProductForUrl } from '@/lib/googleProducts.mjs';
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
              <p className="flex items-center gap-1.5 text-xs font-semibold text-stone-500">
                <GoogleIcon product={item.provider} size={18} />
                {item.provider === 'drive' ? 'Google Drive' : 'Google Classroom'}{item.stale ? ' · Last available check' : ''}
              </p>
              <h3 className="mt-1 font-semibold text-stone-900">{item.title}</h3>
              <p className="mt-1">{item.detail}</p>
              <div className="mt-3 flex flex-wrap gap-4">
                {item.kind === 'calendar' && item.source_id && (
                  <a className="font-semibold underline" href={'/calendar?drive_calendar=' + encodeURIComponent(item.source_id)}>Review days off</a>
                )}
                {url && <a className="inline-flex items-center gap-1.5 underline" href={url} target="_blank" rel="noreferrer">
                  <GoogleIcon product={googleProductForUrl(url)} size={16} /> Open source
                </a>}
                {item.planner_note && <button type="button" disabled={disabled} className="font-semibold underline disabled:opacity-50" onClick={() => {
                  const ok = onAddToNextWeek(item.planner_note);
                  setNotice(ok === false ? 'Make some room in your Week Plan note, then try again.' : 'Added to your Week Plan note for review.');
                }}>Use in Week Plan</button>}
                <button type="button" disabled={Boolean(busyId)} className="underline disabled:opacity-50" onClick={() => dismiss(item.id)}>Dismiss</button>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
