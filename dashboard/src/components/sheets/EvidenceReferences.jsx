export default function EvidenceReferences({ sources, refs, question, disabled, onChange }) {
  const fresh = (id) => ({ source_id: id, start: 1, end: 1 });
  const update = (index, ref) => onChange(refs.map((old, i) => i === index ? ref : old));
  return <details className="mt-2 rounded-lg border p-2 text-sm">
    <summary className="cursor-pointer font-bold">Evidence references ({refs.length})</summary>
    <fieldset disabled={disabled} className="space-y-3 py-2">
      <legend className="sr-only">Evidence for question {question}</legend>
      {refs.map((ref, i) => {
        const source = sources.find(s => s.id === ref.source_id);
        const unit = source?.unit === 'line' ? 'line' : 'paragraph';
        return <fieldset key={i} className="space-y-1 rounded border p-2">
          <legend>Reference {i + 1}</legend>
          <label className="block">Document
            <select className="block w-full" value={ref.source_id} onChange={e => update(i, fresh(e.target.value))}>
              {sources.map(s => <option key={s.id} value={s.id}>{s.label} · {s.title}</option>)}
            </select>
          </label>
          <div className="flex flex-wrap gap-3">
            {['start', 'end'].map((key, n) => <label key={key}>{n ? 'Last' : 'First'} {unit}
              <input className="ml-1 w-16 rounded border px-1" type="number" min={1} max={source?.unit_count}
                value={ref[key] ?? ref.start ?? ''} onChange={e => update(i, { ...ref, [key]: e.target.value ? Number(e.target.value) : '' })}/>
            </label>)}
          </div>
          <label className="block">Exact quotation (optional)
            <input className="block w-full rounded border px-1" value={ref.quote || ''}
              onChange={e => update(i, { ...ref, quote: e.target.value })}/>
          </label>
          <button type="button" className="underline" onClick={() => onChange(refs.filter((_, j) => j !== i))}>
            Remove reference {i + 1}
          </button>
        </fieldset>;
      })}
      <button type="button" className="font-bold underline" onClick={() => onChange([...refs, fresh(sources[0].id)])}>
        Add reference
      </button>
    </fieldset>
  </details>;
}
