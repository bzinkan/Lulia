'use client';

import { useEffect, useRef, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { humanitiesActivities, canMakeActivity, supportsApHistory } from '@/lib/humanities.mjs';

const blank = () => ({ title: '', attribution: '', text: '', unit: 'paragraph' });

export default function HumanitiesComposer({ busy, onMake, replace = false, grade, subject, initialActivity, submitLabel, hideMaps = false }) {
  const [open, setOpen] = useState(false);
  const apClass = supportsApHistory(grade, subject);
  const [mode, setMode] = useState(initialActivity === 'ap_us_history_dbq' && !apClass ? 'close_reading' : initialActivity || 'close_reading');
  const [sets, setSets] = useState([]);
  const [maps, setMaps] = useState([]);
  const [setId, setSetId] = useState('');
  const [docs, setDocs] = useState([]);
  const [draft, setDraft] = useState(blank);
  const [prompt, setPrompt] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const pending = useRef(false);
  const selected = sets.find(s => s.id === setId);
  const shown = selected?.sources || docs;
  const collection = [...new Map(sets.flatMap(set => set.sources || []).map(source => [source.id, source])).values()];
  const ap = mode === 'ap_us_history_dbq';
  const locked = busy || saving;
  useEffect(() => {
    if (!open) return undefined;
    let current = true;
    apiFetch('/api/v1/create/sources/catalog').then(r => {
      if (current) { setSets(r.sets || []); setMaps(r.maps || []); }
    }).catch(() => { if (current) setError('The collection could not be loaded. You can still paste a text.'); });
    return () => { current = false; };
  }, [open]);

  async function attach() {
    if (pending.current || !draft.title.trim() || !draft.text.trim()) return;
    pending.current = true; setSaving(true); setError('');
    try {
      const result = await apiFetch('/api/v1/create/sources', { method: 'POST', body: JSON.stringify(draft) });
      setDocs(prev => [...prev, { ...draft, ...result.source }]);
      setDraft(blank());
    } catch (e) { setError(e.message || 'The text could not be attached.'); }
    finally { pending.current = false; setSaving(false); }
  }

  async function make() {
    if (pending.current || !canMakeActivity(mode, shown.length)) return;
    pending.current = true; setSaving(true); setError('');
    try {
      const message = prompt.trim() || selected?.prompt || humanitiesActivities[mode][0];
      await onMake({ action: 'make', template_id: 'worksheet', message, humanities_activity: mode,
        ...(selected ? { source_set_id: selected.id } : { source_ids: docs.map(doc => doc.id) }) });
    } finally { pending.current = false; setSaving(false); }
  }

  return <details className="cw-starters cw-humanities" open={open} onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>{replace ? 'Replace the source texts' : 'Reading, writing and primary sources'}</summary>
    {open && <div className="humanities-fields">
      <label>Activity <select value={mode} disabled={locked} onChange={e => { setMode(e.target.value); setSetId(''); setError(''); }}>
        {Object.entries(humanitiesActivities).filter(([key]) => key !== 'ap_us_history_dbq' ||
          (apClass && sets.some(s => s.activity === key))).map(([key, spec]) =>
          <option key={key} value={key}>{spec[0]}</option>)}
      </select></label>
      <label>Source collection <select value={setId} disabled={locked} onChange={e => setSetId(e.target.value)}>
        <option value="">{ap ? 'Choose a reviewed set' : 'Paste my own texts'}</option>
        {sets.filter(s => s.activity === mode || (mode === 'classroom_dbq' && s.activity === 'historical_corroboration')).map(s =>
          <option key={s.id} value={s.id}>{s.title} · {s.grade_band}</option>)}
      </select></label>
      {!ap && !selected && collection.length > 0 && docs.length < humanitiesActivities[mode][2] &&
        <label>Add a text from the collection <select disabled={locked} value="" onChange={e => {
          const source = collection.find(s => s.id === e.target.value);
          if (source) setDocs(prev => [...prev, source]);
        }}><option value="">Choose a text</option>{collection.filter(s => !docs.some(d => d.id === s.id)).map(s =>
          <option key={s.id} value={s.id}>{s.title} · {s.attribution}</option>)}</select></label>}
      {shown.map((doc, i) => <div className="humanities-source" key={doc.id}>
        <strong>{selected ? doc.label : 'Document ' + String.fromCharCode(65 + i)} · {doc.title}</strong>
        {doc.attribution && <span>{doc.attribution}</span>}
        <details><summary>Read text</summary><div className="humanities-excerpt">{doc.text}</div></details>
        {!selected && <button type="button" disabled={locked} onClick={() => setDocs(old => old.filter(d => d.id !== doc.id))}>Remove {doc.title}</button>}
      </div>)}
      {!selected && !ap && docs.length < humanitiesActivities[mode][2] && <fieldset disabled={locked}>
        <legend>Paste a text</legend>
        <label>Title <input value={draft.title} maxLength={200} onChange={e => setDraft({ ...draft, title: e.target.value })}/></label>
        <label>Author, date or edition <input value={draft.attribution} maxLength={500} onChange={e => setDraft({ ...draft, attribution: e.target.value })}/></label>
        <label>Number by <select value={draft.unit} onChange={e => setDraft({ ...draft, unit: e.target.value })}>
          <option value="paragraph">Paragraph</option><option value="line">Line (poetry)</option>
        </select></label>
        <label>Exact excerpt <textarea value={draft.text} rows={5} maxLength={20000} onChange={e => setDraft({ ...draft, text: e.target.value })}/></label>
        <button type="button" disabled={!draft.text.trim() || !draft.title.trim()} onClick={attach}>Attach text</button>
      </fieldset>}
      <label>What should students investigate? <textarea value={prompt} onChange={e => setPrompt(e.target.value)} placeholder={selected?.prompt || 'What question should the evidence help answer?'} rows={2}/></label>
      {error && <p role="alert">{error}</p>}
      <button type="button" className="action-primary" disabled={locked || !canMakeActivity(mode, shown.length) || (ap && !selected) || (!selected && !!draft.text.trim())} onClick={make}>
        {submitLabel || (replace ? 'Generate a new version' : 'Create activity')}
      </button>
      {!replace && !hideMaps && maps.length > 0 && <fieldset disabled={locked}><legend>Map activities</legend>{maps.map(map =>
        <button type="button" key={map.id} onClick={() => onMake({ action:'make', template_id:'worksheet', humanities_map_id:map.id, message:map.title })}>{map.title}</button>)}</fieldset>}
    </div>}
  </details>;
}
