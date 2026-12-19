import { useState } from 'react';
import { outlineFor } from '@/lib/lessonCollection.mjs';
import LessonEvidence from './LessonEvidence';

export default function PackageAppearance({ looks, value, days, change, remember, disabled, saved }) {
  const [dayIndex, setDayIndex] = useState(0);
  const [saving, setSaving] = useState(false);
  const day = days[dayIndex] || days[0];
  const outline = outlineFor(day);
  const mono = value === 'ink_saver';
  const formal = value === 'academic';
  const workbook = value === 'workbook';
  const illustrated = value === 'illustrated';
  const color = mono ? '#171717' : formal ? '#20364c' : '#194637';
  const background = mono || formal ? '#fff' : illustrated ? '#fff6df' : '#ecf4ed';
  return <fieldset className="mb-4 min-w-0 rounded-xl border border-[var(--border)] p-4" disabled={disabled || saving}>
    <legend className="px-2 text-sm font-bold">Print style for the whole package</legend>
    <div className="grid gap-4 sm:grid-cols-[minmax(165px,1fr)_minmax(0,2fr)]">
      <div>
        <label className="block text-xs font-bold">Appearance
          <select value={value} onChange={e => change(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-[var(--control-border)] bg-[var(--warm-card)] p-2 text-sm">
            {looks.map(look => <option key={look.id} value={look.id}>{look.label}</option>)}
          </select>
        </label>
        <p className="mt-2 text-xs leading-relaxed">{looks.find(look => look.id === value)?.hint} Applies to printable materials when you approve.</p>
        <button type="button" className="mt-3 min-h-10 text-left text-sm font-bold underline disabled:no-underline"
          disabled={saved === value} onClick={async () => {
            setSaving(true);
            try { await remember(value); } finally { setSaving(false); }
          }}>{saving ? 'Saving…' : saved === value ? 'Current class style' : 'Remember for this class'}</button>
      </div>
      <div className="min-w-0">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs font-bold">
          Style preview
          {days.length > 1 && <select aria-label="Preview lesson day" className="rounded border border-[var(--control-border)] p-1"
            value={day.day} onChange={e => setDayIndex(days.findIndex(d => d.day === e.target.value))}>
            {days.map((d,i) => <option value={d.day} key={d.day}>Day {i+1}</option>)}
          </select>}
        </div>
        <article className="overflow-hidden rounded-lg border border-stone-300 bg-white shadow-sm"
          style={{color, fontFamily:formal ? 'Georgia,serif' : 'system-ui,sans-serif',overflowWrap:'anywhere'}}>
          <header className="flex items-center gap-3 px-4 py-3" style={{background, borderBottom:(formal ? '3px double ' : '1px solid ') + color}}>
            {illustrated && <img src="/icons/chalkboard.svg" alt="" width="40" height="40" />}
            <h3 className="font-bold leading-snug" style={{fontSize:illustrated ? '20px':'17px'}}>{day.topic || day.title}</h3>
          </header>
          <div className="space-y-2 px-4 py-3 text-sm">
            <p>{workbook && <strong>01 · </strong>}{outline.objectives[0]}</p>
            {outline.terms && <p className="text-xs font-semibold">{outline.terms}</p>}
            {outline.visual && <p className="border-l-2 pl-2 text-xs leading-normal" style={{borderColor:color}}>
              <strong>Planned visual · </strong>{outline.visual}</p>}
            <LessonEvidence day={day} background={background} />
          </div>
        </article>
      </div>
    </div>
  </fieldset>;
}
