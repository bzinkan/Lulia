'use client';

import { useId, useState } from 'react';
import { ChevronDown, Search, X } from 'lucide-react';
import { shelfOptions } from '@/lib/worksheetShelf.mjs';
import styles from './WorksheetCover.module.css';
import { BAND_LABELS, TYPE_LABELS, TYPE_ORDER, gradeLabel } from '@/lib/worksheetLibrary';

const chipStyle = active => ({
  background: active ? 'var(--action-terracotta)' : 'var(--cream)',
  color: active ? '#fff' : 'var(--text-mid)',
  border: `1px solid ${active ? 'var(--action-terracotta)' : 'var(--border)'}`,
});

function Chip({ active, onClick, children, title }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      title={title}
      className="px-3 py-1.5 min-h-9 rounded-full text-[12px] font-bold"
      style={chipStyle(active)}
    >
      {children}
    </button>
  );
}

function Section({ label, children }) {
  return (
    <div className="flex flex-col gap-2" role="group" aria-label={label}>
      <p className="text-[11px] font-extrabold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>{label}</p>
      <div className="flex flex-wrap gap-1.5">{children}</div>
    </div>
  );
}

/**
 * Filter rail for the Worksheet Library. `facets` comes from GET /prebuilt-worksheets/facets
 * so only shelves with content are offered. `filters` = { grade_band, grade_level, subject,
 * unit_title, activity_type, q }.
 */
export default function WorksheetFilters({ facets, filters, onChange, searchDraft, onSearchDraft, onSearchSubmit }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const description = [gradeLabel(filters.grade_level) || filters.grade_band, filters.subject,
    TYPE_LABELS[filters.activity_type], filters.unit_title].filter(Boolean).join(' · ');
  const grades = facets?.grades || [];
  const { gradesInBand, subjectNames, units } = shelfOptions(facets, filters);
  const bands = Array.from(new Set(grades.map(g => g.grade_band)));
  const types = (facets?.types || []).slice().sort((a, b) => TYPE_ORDER.indexOf(a.activity_type) - TYPE_ORDER.indexOf(b.activity_type));

  const set = patch => onChange({ ...filters, ...patch });

  return (
    <aside
      className="rounded-2xl p-4 flex flex-col gap-5"
      style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' }}
    >
      <form
        onSubmit={e => { e.preventDefault(); onSearchSubmit(); }}
        className="flex items-center gap-2 rounded-xl px-3 py-2"
        style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}
      >
        <Search className="w-4 h-4 shrink-0" style={{ color: 'var(--text-light)' }} />
        <input
          value={searchDraft}
          onChange={e => onSearchDraft(e.target.value)}
          placeholder="Find a worksheet…"
          className="min-w-0 flex-1 bg-transparent text-[13px]"
          style={{ color: 'var(--text-dark)' }}
          aria-label="Search worksheets"
        />
        {searchDraft && (
          <button type="button" onClick={() => { onSearchDraft(''); onChange({ ...filters, q: '' }); }} aria-label="Clear search">
            <X className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
          </button>
        )}
      </form>

      <button className={styles.filterToggle} type="button" aria-expanded={open} aria-controls={id}
        onClick={() => setOpen(value => !value)}>
        <span><strong>Filters</strong>{description ? ` · ${description}` : ' · All worksheets'}</span>
        <ChevronDown size={18} aria-hidden />
      </button>
      <div id={id} className={styles.filters} data-open={open}>
        <Section label="Grade band">
          <Chip active={!filters.grade_band} onClick={() => set({ grade_band: '', grade_level: '', subject: '', unit_title: '' })}>All</Chip>
          {bands.map(band => (
            <Chip key={band} active={filters.grade_band === band} title={BAND_LABELS[band]} onClick={() => set({ grade_band: band, grade_level: '', subject: '', unit_title: '' })}>
              {band}
            </Chip>
          ))}
        </Section>

        <Section label="Grade">
          <Chip active={!filters.grade_level} onClick={() => set({ grade_level: '', subject: '', unit_title: '' })}>Any</Chip>
          {gradesInBand.map(g => (
            <Chip key={g.grade_level} active={filters.grade_level === g.grade_level} title={`${g.count} items`} onClick={() => set({ grade_level: g.grade_level, grade_band: g.grade_band, subject: '', unit_title: '' })}>
              {gradeLabel(g.grade_level)}
            </Chip>
          ))}
        </Section>

        <Section label="Subject">
          <Chip active={!filters.subject} onClick={() => set({ subject: '', unit_title: '' })}>Any</Chip>
          {subjectNames.map(name => (
            <Chip key={name} active={filters.subject === name} onClick={() => set({ subject: name, unit_title: '' })}>{name}</Chip>
          ))}
        </Section>

        {units.length > 0 && units.length <= 40 && (
          <div className="flex flex-col gap-2">
            <p className="text-[11px] font-extrabold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>Unit</p>
            <select
              aria-label="Unit"
              value={filters.unit_title}
              onChange={e => set({ unit_title: e.target.value })}
              className="rounded-xl px-3 py-2 text-[13px] font-semibold"
              style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
            >
              <option value="">Any unit</option>
              {Array.from(new Set(units.map(u => u.unit_title))).map(name => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          </div>
        )}

        <Section label="Type">
          <Chip active={!filters.activity_type} onClick={() => set({ activity_type: '' })}>All</Chip>
          {types.map(t => (
            <Chip key={t.activity_type} active={filters.activity_type === t.activity_type} title={`${t.count} items`} onClick={() => set({ activity_type: t.activity_type })}>
              {TYPE_LABELS[t.activity_type] || t.label}
            </Chip>
          ))}
        </Section>
      </div>
    </aside>
  );
}
