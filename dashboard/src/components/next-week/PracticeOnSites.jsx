'use client';

import { useEffect, useState } from 'react';
import { Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { newLine, toggleDay } from '@/lib/practiceLines.mjs';

const MAX_LINES = 10;
const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };

function problem(error) {
  const text = String(error?.message || '').replace(/^API \d+: /, '');
  try {
    const body = JSON.parse(text);
    return body.error || body.detail || "Lulia couldn't save that.";
  } catch {
    return text || "Lulia couldn't save that.";
  }
}

/**
 * Practice on the teacher's own sites (Phase 82). The teacher adds the sites they
 * use (IXL, Quill, ...) and writes a practice line for a day of the week. Lulia
 * plans around each line and shows it on the day; it never makes or assigns it.
 * A line may be on several days, chosen with a button for each planned day (Phase 105).
 *
 * days: [{ key: 'mon', label: 'Mon, Nov 30' }]. lines: [{ days: ['tue', 'thu'], site, what, ref }].
 */
export default function PracticeOnSites({ classId, days, lines, onChange, disabled = false, footer = null }) {
  const [sites, setSites] = useState(null);
  const [catalog, setCatalog] = useState([]);
  const [saved, setSaved] = useState([]);
  const [editing, setEditing] = useState(false);
  const [ownName, setOwnName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!classId) return;
    let live = true;
    apiFetch('/api/v1/next-week/practice-sites?class_id=' + encodeURIComponent(classId)).then(data => {
      if (!live) return;
      setSites(data.sites || []);
      setCatalog(data.catalog || []);
      setSaved(data.saved || []);
    }).catch(() => { if (live) setSites([]); });
    return () => { live = false; };
  }, [classId]);

  async function saveSites(next) {
    setBusy(true); setError('');
    try {
      const data = await apiFetch('/api/v1/next-week/practice-sites', {
        method: 'PUT',
        body: JSON.stringify({ sites: next.map(site => (site.id && !site.id.startsWith('own:') ? { id: site.id } : { name: site.name })) }),
      });
      setSites(data.sites || []);
      const kept = new Set((data.sites || []).map(site => site.id));
      onChange(lines.filter(line => kept.has(line.site)));
      return true;
    } catch (cause) {
      setError(problem(cause));
      return false;
    } finally {
      setBusy(false);
    }
  }

  function addLine() {
    if (!sites?.length || !days.length || lines.length >= MAX_LINES) return;
    onChange([...lines, newLine(days, sites[0].id)]);
  }

  function changeLine(index, patch) {
    onChange(lines.map((line, i) => (i === index ? { ...line, ...patch } : line)));
  }

  if (sites === null) return null;
  const chosen = new Set(sites.map(site => site.id));
  const addable = catalog.filter(site => !chosen.has(site.id));

  return (
    <div className="mt-5 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>Practice on your sites</h3>
        {sites.length > 0 && !editing && (
          <button type="button" disabled={disabled} onClick={() => setEditing(true)}
            className="text-[12px] font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
            Edit sites
          </button>
        )}
      </div>
      <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
        Practice your class does on another site this week. Lulia plans around it and puts it on the day; it doesn&apos;t make it.
      </p>
      {sites.length > 0 && !editing && (
        <div className="flex flex-wrap gap-1.5 mt-2" aria-label="Your sites">
          {sites.map(site => (
            <span key={site.id} className="rounded-full px-2.5 py-1 text-[12px] font-bold"
              style={{ background: 'white', border: '1px solid var(--coral)', color: 'var(--coral)' }}>
              {site.name}
            </span>
          ))}
        </div>
      )}

      {(editing || sites.length === 0) && (
        <div className="mt-3 rounded-xl p-3" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
          {sites.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-2" aria-label="Your sites">
              {sites.map(site => (
                <span key={site.id} className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[12px] font-bold"
                  style={{ background: 'white', border: '1px solid var(--coral)', color: 'var(--coral)' }}>
                  {site.name}
                  <button type="button" aria-label={`Remove ${site.name}`} disabled={busy || disabled}
                    onClick={() => saveSites(sites.filter(s => s.id !== site.id))}>
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
          <p className="text-[12px] font-bold mb-1.5" style={{ color: 'var(--text-mid)' }}>
            {sites.length ? 'Add another site' : 'Add the sites you use'}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {addable.map(site => (
              <button key={site.id} type="button" disabled={busy || disabled} onClick={() => saveSites([...sites, site])}
                className="rounded-full px-2.5 py-1 text-[12px] font-bold disabled:opacity-50"
                style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
                + {site.name}
              </button>
            ))}
          </div>
          <form className="flex gap-2 mt-2" onSubmit={async e => {
            e.preventDefault();
            if (ownName.trim() && await saveSites([...sites, { name: ownName.trim() }])) setOwnName('');
          }}>
            <input value={ownName} onChange={e => setOwnName(e.target.value)} maxLength={40} disabled={busy || disabled}
              placeholder="Not on the list? Type the site's name" aria-label="Another site, by name"
              className="flex-1 min-w-0 rounded-xl px-3 py-1.5 text-[12px]" style={field} />
            <button type="submit" disabled={busy || disabled || !ownName.trim()}
              className="rounded-xl px-3 py-1.5 text-[12px] font-bold disabled:opacity-50"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>Add</button>
          </form>
          {sites.length > 0 && (
            <button type="button" onClick={() => setEditing(false)} className="mt-2 text-[12px] font-bold" style={{ color: 'var(--coral)' }}>
              Done
            </button>
          )}
        </div>
      )}

      {sites.length > 0 && (
        <div className="mt-3 space-y-2">
          {lines.map((line, index) => {
            const targets = saved.filter(target => target.site === line.site);
            return (
              <div key={index} className="rounded-xl p-2.5" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                <div className="flex flex-wrap items-center gap-2">
                  <div role="group" aria-label="Days" className="flex gap-1">
                    {days.map(day => {
                      const on = (line.days || []).includes(day.key);
                      return (
                        <button key={day.key} type="button" disabled={disabled} aria-pressed={on} title={day.label}
                          aria-label={day.label}
                          onClick={() => onChange(lines.map((l, i) => (i === index ? toggleDay(l, day.key, days.map(d => d.key)) : l)))}
                          className="rounded-lg px-2 py-1 text-[12px] font-bold disabled:opacity-50"
                          style={on
                            ? { background: 'var(--coral)', border: '1px solid var(--coral)', color: 'white' }
                            : { background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                          {day.label.split(',')[0]}
                        </button>
                      );
                    })}
                  </div>
                  <select value={line.site} disabled={disabled} aria-label="Site" onChange={e => changeLine(index, { site: e.target.value, ref: null })}
                    className="flex-1 min-w-[7rem] rounded-lg px-2 py-1 text-[12px]" style={field}>
                    {sites.map(site => <option key={site.id} value={site.id}>{site.name}</option>)}
                  </select>
                  <button type="button" aria-label="Remove this practice" disabled={disabled}
                    onClick={() => onChange(lines.filter((_, i) => i !== index))} style={{ color: 'var(--text-mid)' }}>
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <input value={line.what} disabled={disabled} maxLength={120} aria-label="What to practice"
                  onChange={e => changeLine(index, { what: e.target.value, ref: null })}
                  placeholder="What to practice, e.g. Graph points on a coordinate plane"
                  className="mt-2 w-full rounded-lg px-2 py-1 text-[12px]" style={field} />
                {targets.length > 0 && (
                  <select value="" disabled={disabled} aria-label="Use a saved target"
                    onChange={e => { const target = targets[Number(e.target.value)]; if (target) changeLine(index, { what: target.what, ref: target.ref }); }}
                    className="mt-2 w-full rounded-lg px-2 py-1 text-[12px]" style={field}>
                    <option value="">Use a skill you saved from your {sites.find(s => s.id === line.site)?.name} results...</option>
                    {targets.map((target, i) => <option key={i} value={i}>{target.what}{target.ref ? ` (${target.ref})` : ''}</option>)}
                  </select>
                )}
              </div>
            );
          })}
          {lines.length < MAX_LINES && days.length > 0 && (
            <button type="button" disabled={disabled} onClick={addLine}
              className="inline-flex items-center gap-1 text-[12px] font-bold" style={{ color: 'var(--coral)' }}>
              <Plus className="w-3.5 h-3.5" /> Add practice
            </button>
          )}
        </div>
      )}
      {footer}
      {error && <p role="alert" className="mt-2 text-[12px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
    </div>
  );
}
