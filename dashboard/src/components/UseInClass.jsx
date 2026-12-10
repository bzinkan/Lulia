'use client';

import { useState } from 'react';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';

export default function UseInClass({ material, preferredClassId, disabled, onSend }) {
  const { teacher } = useAuth();
  const { classes } = useClassContext();
  const [open, setOpen] = useState(false);
  const [chosen, setChosen] = useState('');
  const [day, setDay] = useState('');
  const [saved, setSaved] = useState([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  if (!['complete', 'ready'].includes(material.status) || !Array.isArray(material.used_class_ids)) return null;

  const used = new Set([...material.used_class_ids, ...saved]);
  const available = classes.filter(c => !used.has(c.class_id));
  const target = [chosen, preferredClassId].find(id => available.some(c => c.class_id === id)) || available[0]?.class_id;
  const noun = teacher?.workspace_environment === 'high_school' ? 'period' : 'class';

  async function save() {
    if (!target || busy || disabled) return;
    setBusy(true);
    setMessage('');
    try {
      const result = onSend ? await onSend(target, day || null) : await apiFetch(
        `/api/v1/assignments/${material.assignment_id}/use-in-class`,
        { method: 'POST', body: JSON.stringify({ class_id: target, assigned_date: day || null }) }
      );
      if (!result) return;
      setSaved(prev => [...prev, target]);
      setMessage(`Available in ${result.class_name}.`);
      setDay('');
      setOpen(false);
    } catch (error) {
      setMessage(plainError(error, `Could not add the material to that ${noun}.`));
    } finally {
      setBusy(false);
    }
  }

  const button = 'action-secondary rounded-lg px-3 py-2 text-sm font-medium disabled:opacity-50';
  return (
    <div className="flex flex-wrap items-center gap-2">
      {!!available.length && !open && (
        <button type="button" className={button} disabled={disabled} onClick={() => { setOpen(true); setMessage(''); }}>
          {used.size ? `Use in another ${noun}` : `Use in a ${noun}`}
        </button>
      )}
      {open && available.length > 0 && <>
        <label className="text-sm">Choose a {noun}
          <select value={target} disabled={busy} onChange={e => setChosen(e.target.value)} className="ml-1 rounded border p-1">
            {available.map(c => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
          </select>
        </label>
        <label className="text-sm">Date (optional)
          <input type="date" value={day} disabled={busy} onChange={e => setDay(e.target.value)} className="ml-1 rounded border p-1" />
        </label>
        <button type="button" className="action-primary rounded-lg px-3 py-2 text-sm" onClick={save} disabled={busy || disabled}>
          {busy ? 'Saving…' : 'Add for 0 credits'}
        </button>
        <button type="button" className={button} onClick={() => setOpen(false)} disabled={busy}>Cancel</button>
      </>}
      {message && <span role="status" className="text-sm">{message}</span>}
    </div>
  );
}
