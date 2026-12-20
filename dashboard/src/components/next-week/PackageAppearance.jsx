import { useState } from 'react';
import { measurementPreview, outlineFor } from '@/lib/lessonCollection.mjs';
import LessonEvidence from './LessonEvidence';

function ScalePreview({ day, background, mono, illustrated }) {
  const [table, showTable] = useState(false);
  const drawings = measurementPreview(day);
  if (!drawings) return <LessonEvidence day={day} background={background} />;
  const { unit, cell, rectangles } = drawings;
  const height = cell * Math.max(...rectangles.map(r => r.rows)) + 6;
  return <div className="pt-1">
    <div className="flex flex-wrap gap-1" role="group" aria-label="Compare measurements">
      {['Scale drawings', 'Data table'].map((label, index) => {
        const active = table === Boolean(index);
        return <button key={label} type="button" aria-pressed={active} onClick={() => showTable(Boolean(index))}
          className="min-h-10 rounded-lg border px-3 py-2 text-xs font-bold focus-visible:outline focus-visible:outline-offset-2"
          style={{ background: active ? (mono ? '#222' : '#194637') : 'white', color: active ? 'white' : 'inherit',
            borderColor: active ? 'transparent' : '#acb9b5' }}>{label}</button>;
      })}
    </div>
    {table ? <LessonEvidence day={day} background={background} /> : <figure className="mt-3">
      <figcaption className="mb-2 text-xs font-semibold">Each grid uses the same scale. One square measures 1&nbsp;{unit} on each side.</figcaption>
      <div className="grid gap-2" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%, max(204px, 45%)),1fr))' }}>
        {rectangles.map(({ name, columns, rows }, i) => {
          const w = columns * cell, h = rows * cell;
          const tint = illustrated ? ['#dcece3', '#fae2d3', '#dcebf5', '#fcf0ca'][i % 4] : background;
          return <div key={name} className="min-w-0 rounded-lg border border-stone-300 p-2">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-2 text-[13px]">
              <strong>{name}</strong><span className="tabular-nums">{columns}&nbsp;{unit} × {rows}&nbsp;{unit}</span>
            </div>
            <div className="grid place-items-center" style={{ height }}>
              <svg viewBox={`0 0 186 ${height}`} width="186" height={height} aria-hidden="true" className="h-auto max-w-full">
                <g transform={`translate(${(186 - w) / 2} ${(height - h) / 2})`} stroke="currentColor">
                  <rect width={w} height={h} fill={tint} strokeWidth="2" />
                  {Array.from({ length: columns - 1 }, (_, j) =>
                    <line key={j} x1={(j + 1) * cell} x2={(j + 1) * cell} y2={h} />)}
                  {Array.from({ length: rows - 1 }, (_, j) =>
                    <line key={j} y1={(j + 1) * cell} y2={(j + 1) * cell} x2={w} />)}
                </g>
              </svg>
            </div>
          </div>;
        })}
      </div>
    </figure>}
  </div>;
}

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
            <ScalePreview day={day} background={background} mono={mono} illustrated={illustrated} />
          </div>
        </article>
      </div>
    </div>
  </fieldset>;
}
