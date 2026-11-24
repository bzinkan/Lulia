'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Loader2, Plus, Search, Sparkles, Trash2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';

function plainError(error) {
  const fallback = "Lulia couldn't do that. Check your connection and try again.";
  const match = String(error?.message || '').match(/^API \d+: ([\s\S]*)$/);
  if (!match) return fallback;
  try {
    const body = JSON.parse(match[1]);
    const message = body.error || body.detail;
    return typeof message === 'string' ? message : fallback;
  } catch {
    return fallback;
  }
}

export function gradeLabel(grade) {
  const text = String(grade || '').trim();
  if (!text) return 'Another grade';
  if (text.toUpperCase() === 'K') return 'Kindergarten';
  if (text.includes('-')) return `Grades ${text}`;
  const number = Number(text);
  if (!Number.isInteger(number)) return `Grade ${text}`;
  const tail = number % 100 >= 11 && number % 100 <= 13 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[number % 10] || 'th');
  return `${number}${tail} grade`;
}

function GradeTag({ grade }) {
  return (
    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
      {gradeLabel(grade)}
    </span>
  );
}

const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };

/** The chosen standards, with a search to add any other from the class's grade or the grades beside it. */
function StandardPicker({ codes, offered, onChange, catalog, known, disabled }) {
  const [query, setQuery] = useState('');
  const byCode = useMemo(() => Object.fromEntries((catalog?.standards || []).map(s => [s.code, s])), [catalog]);

  const results = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return (catalog?.standards || [])
      .filter(s => !offered.includes(s.code))
      .filter(s => {
        const text = `${s.code} ${s.description} ${s.domain}`.toLowerCase();
        return words.every(word => text.includes(word));
      })
      .slice(0, 8);
  }, [query, catalog, offered]);

  function toggle(code) {
    onChange(codes.includes(code) ? codes.filter(c => c !== code) : [...codes, code], offered);
  }

  function add(code) {
    onChange([...codes, code], [...offered, code]);
    setQuery('');
  }

  return (
    <div>
      {offered.length > 0 ? (
        <div className="space-y-1.5 max-h-[230px] overflow-y-auto pr-1">
          {offered.map(code => {
            const standard = byCode[code];
            const description = standard?.description || known?.[code]?.description;
            const otherGrade = standard ? standard.other_grade : known?.[code]?.other_grade;
            const grade = standard?.grade || known?.[code]?.grade_level;
            const picked = codes.includes(code);
            return (
              <label key={code} className="flex items-start gap-2 rounded-xl px-3 py-2 cursor-pointer focus-within:ring-2"
                style={{ background: picked ? 'var(--cream)' : 'white', border: picked ? '1px solid var(--coral)' : '1px solid var(--border)' }}>
                <input type="checkbox" checked={picked} disabled={disabled} onChange={() => toggle(code)} className="mt-0.5" style={{ accentColor: 'var(--coral)' }} />
                <span className="text-[11px] font-mono font-bold flex-shrink-0 mt-0.5" style={{ color: 'var(--text-mid)' }}>{code}</span>
                <span className="flex-1 min-w-0 text-[13px]" style={{ color: 'var(--text-dark)' }}>{description || 'Wording not on file'}</span>
                {otherGrade && <GradeTag grade={grade} />}
              </label>
            );
          })}
        </div>
      ) : (
        <p className="text-[13px] rounded-xl px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
          No standards yet. Search below to add some.
        </p>
      )}

      <div className="relative mt-2">
        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-light)' }} />
        <input
          value={query}
          disabled={disabled || !catalog}
          onChange={e => setQuery(e.target.value)}
          aria-label="Search standards to add"
          placeholder="Search standards, like fractions or 5.NF"
          className="w-full rounded-xl pl-9 pr-3 py-2 text-[13px]"
          style={inputStyle}
        />
      </div>
      {query.trim() && (
        <div className="mt-1.5 space-y-1 max-h-[190px] overflow-y-auto pr-1">
          {results.length === 0 && (
            <p className="text-[12px] px-1 py-1" style={{ color: 'var(--text-light)' }}>No matching standards.</p>
          )}
          {results.map(standard => (
            <button key={standard.code} type="button" onClick={() => add(standard.code)}
              className="w-full flex items-start gap-2 text-left rounded-lg px-2 py-1.5 transition-colors hover:bg-black/5">
              <Plus className="w-4 h-4 mt-0.5 flex-shrink-0" style={{ color: 'var(--coral)' }} />
              <span className="text-[11px] font-mono font-bold flex-shrink-0 mt-0.5" style={{ color: 'var(--text-mid)' }}>{standard.code}</span>
              <span className="flex-1 min-w-0 text-[12px]" style={{ color: 'var(--text-dark)' }}>{standard.description}</span>
              {standard.other_grade && <GradeTag grade={standard.grade} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Add one unit, paste a whole list, or edit a unit. Nothing is stored until Save. */
export default function OwnUnitsDialog({ classId, classLabel, startMode = 'one', unit = null, knownStandards = {}, onClose, onSaved }) {
  const isEdit = Boolean(unit);
  const base = `/api/v1/classes/${classId}/intelligence/curriculum`;
  const [mode, setMode] = useState(isEdit ? 'one' : startMode);
  const [catalog, setCatalog] = useState(null);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);

  // One unit
  const startCodes = useMemo(() => (unit?.standards_list || []).map(s => s.code), [unit]);
  const [name, setName] = useState(unit?.unit_name || '');
  const [about, setAbout] = useState(unit?.topic || '');
  const [codes, setCodes] = useState(startCodes);
  const [offered, setOffered] = useState(startCodes);

  // A pasted list
  const [listText, setListText] = useState('');
  const [drafts, setDrafts] = useState(null);
  const listRef = useRef(null);
  // The grey text: the state's units for this grade that the class doesn't have yet. Tab types it.
  const suggestion = useMemo(
    () => (catalog?.state_units || []).filter(u => !u.in_class).map(u => u.name).join('\n'),
    [catalog],
  );

  useEffect(() => {
    let stale = false;
    apiFetch(`${base}/catalog`)
      .then(data => {
        if (stale) return;
        setCatalog(data);
        if (data.note) setNote(data.note);
      })
      .catch(e => { if (!stale) setError(plainError(e)); });
    return () => { stale = true; };
  }, [base]);

  useEffect(() => {
    function onKey(event) {
      if (event.key === 'Escape' && !busy) onClose();
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [busy, onClose]);

  async function suggestForOne() {
    if (busy || (!name.trim() && !about.trim())) return;
    setBusy('suggest'); setError(''); setNote('');
    try {
      const result = await apiFetch(`${base}/own-units/draft`, {
        method: 'POST',
        body: JSON.stringify({ name: name.trim(), text: about.trim(), single: true }),
      });
      const suggested = result.units?.[0]?.codes || [];
      setOffered(prev => [...prev, ...suggested.filter(c => !prev.includes(c))]);
      setCodes(prev => [...prev, ...suggested.filter(c => !prev.includes(c))]);
      if (result.note) setNote(result.note);
      else if (!suggested.length) setNote('Lulia found no close match. Search below to add standards.');
    } catch (e) {
      setError(plainError(e));
    } finally {
      setBusy('');
    }
  }

  function takeSuggestion() {
    if (busy || listText || !suggestion) return;
    setListText(suggestion);
    requestAnimationFrame(() => {
      const box = listRef.current;
      if (!box) return;
      box.focus();
      box.setSelectionRange(suggestion.length, suggestion.length);
    });
  }

  function onListKey(event) {
    if (event.key !== 'Tab' || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
    if (listText || !suggestion) return;
    event.preventDefault();
    takeSuggestion();
  }

  async function draftList() {
    if (busy || !listText.trim()) return;
    setBusy('draft'); setError(''); setNote('');
    try {
      const result = await apiFetch(`${base}/own-units/draft`, {
        method: 'POST',
        body: JSON.stringify({ text: listText }),
      });
      setDrafts((result.units || []).map((draft, index) => ({
        key: `${index}-${draft.name}`,
        name: draft.name,
        summary: draft.summary || '',
        codes: draft.codes || [],
        offered: draft.codes || [],
      })));
      if (result.note) setNote(result.note);
    } catch (e) {
      setError(plainError(e));
    } finally {
      setBusy('');
    }
  }

  function changeDraft(key, changes) {
    setDrafts(prev => prev.map(d => (d.key === key ? { ...d, ...changes } : d)));
  }

  async function save() {
    if (busy) return;
    setBusy('save'); setError('');
    try {
      if (isEdit) {
        await apiFetch(`${base}/own-units/${unit.calendar_id}`, {
          method: 'PUT',
          body: JSON.stringify({ name: name.trim(), summary: about.trim(), standards: codes }),
        });
      } else {
        const units = mode === 'one'
          ? [{ name: name.trim(), summary: about.trim(), standards: codes }]
          : drafts.map(d => ({ name: d.name.trim(), summary: d.summary.trim(), standards: d.codes }));
        await apiFetch(`${base}/own-units`, { method: 'POST', body: JSON.stringify({ units }) });
      }
      await onSaved();
    } catch (e) {
      setError(plainError(e));
      setBusy('');
    }
  }

  async function removeUnit() {
    if (busy) return;
    setBusy('delete'); setError('');
    try {
      await apiFetch(`${base}/own-units/${unit.calendar_id}`, { method: 'DELETE' });
      await onSaved();
    } catch (e) {
      setError(plainError(e));
      setBusy('');
    }
  }

  const reviewing = mode === 'list' && drafts !== null;
  const canSave = !busy && (mode === 'one'
    ? name.trim().length > 0
    : Boolean(drafts?.length) && drafts.every(d => d.name.trim().length > 0));
  const title = isEdit ? 'Edit unit' : reviewing ? 'Review your units' : 'Add your own units';

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => { if (!busy) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-labelledby="own-units-title"
        className="rounded-card p-6 w-full max-w-2xl mx-4 max-h-[92vh] overflow-y-auto"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={e => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 id="own-units-title" className="font-serif text-[21px]" style={{ color: 'var(--text-dark)' }}>{title}</h3>
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              {reviewing ? 'Check the standards. Nothing is saved until you press Save.' : `For ${classLabel || 'this class'}`}
            </p>
          </div>
          <button type="button" aria-label="Close" disabled={Boolean(busy)} onClick={onClose} className="p-1 rounded-lg" style={{ color: 'var(--text-mid)' }}>
            <X className="w-5 h-5" />
          </button>
        </div>

        {!isEdit && !reviewing && (
          <div className="flex gap-3 mt-4">
            {[
              { id: 'one', label: 'One unit', desc: 'Name it and choose its standards' },
              { id: 'list', label: 'Paste my list', desc: 'Lulia drafts all of them' },
            ].map(option => (
              <button key={option.id} type="button" aria-pressed={mode === option.id} disabled={Boolean(busy)}
                onClick={() => { setMode(option.id); setError(''); }}
                className="flex-1 p-3 rounded-xl text-left"
                style={{
                  border: mode === option.id ? '2px solid var(--coral)' : '1px solid var(--border)',
                  background: mode === option.id ? 'var(--cream)' : 'white',
                }}>
                <div className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{option.label}</div>
                <div className="text-[11px]" style={{ color: 'var(--text-light)' }}>{option.desc}</div>
              </button>
            ))}
          </div>
        )}

        {note && (
          <p className="text-[12px] rounded-lg px-3 py-2 mt-4" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>{note}</p>
        )}

        {mode === 'one' && (
          <div className="mt-4 space-y-3">
            <div>
              <label htmlFor="own-unit-name" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>Unit name</label>
              <input id="own-unit-name" value={name} maxLength={120} disabled={Boolean(busy)} onChange={e => setName(e.target.value)}
                placeholder="Module 6: Fractions" className="w-full rounded-xl px-3 py-2 text-[14px]" style={inputStyle} />
            </div>
            <div>
              <label htmlFor="own-unit-about" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>What&apos;s in it?</label>
              <textarea id="own-unit-about" value={about} maxLength={300} rows={2} disabled={Boolean(busy)} onChange={e => setAbout(e.target.value)}
                placeholder="Adding and subtracting fractions, GCF and LCM"
                className="w-full rounded-xl px-3 py-2 text-[13px] resize-none" style={inputStyle} />
              <button type="button" onClick={suggestForOne} disabled={Boolean(busy) || (!name.trim() && !about.trim())}
                className="mt-1.5 inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50"
                style={{ background: 'var(--cream)', color: 'var(--coral)', border: '1px solid var(--border)' }}>
                {busy === 'suggest' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                {busy === 'suggest' ? 'Finding standards...' : 'Suggest standards'}
              </button>
            </div>
            <div>
              <div className="text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>Standards</div>
              <StandardPicker codes={codes} offered={offered} catalog={catalog} known={knownStandards} disabled={Boolean(busy)}
                onChange={(nextCodes, nextOffered) => { setCodes(nextCodes); setOffered(nextOffered); }} />
            </div>
          </div>
        )}

        {mode === 'list' && !reviewing && (
          <div className="mt-4">
            <label htmlFor="own-unit-list" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>Your units</label>
            <textarea id="own-unit-list" ref={listRef} value={listText} maxLength={4000} rows={7} disabled={Boolean(busy)}
              onChange={e => setListText(e.target.value)} onKeyDown={onListKey}
              aria-describedby={suggestion && !listText ? 'own-unit-tab-hint' : undefined}
              placeholder={catalog ? (suggestion || 'Type or paste your units, one on each line.') : ''}
              className="w-full rounded-xl px-3 py-2 text-[13px] resize-none" style={inputStyle} />
            {suggestion && !listText && (
              <button type="button" id="own-unit-tab-hint" onClick={takeSuggestion} disabled={Boolean(busy)}
                className="mt-1 inline-flex items-center gap-2 rounded-lg px-1.5 py-1 text-[12px] text-left transition-colors hover:bg-black/5"
                style={{ color: 'var(--text-mid)' }}>
                <kbd className="px-1.5 py-0.5 rounded-md text-[11px] font-bold font-sans flex-shrink-0"
                  style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>Tab</kbd>
                Use your state&apos;s units for this grade, then change any of them
              </button>
            )}
          </div>
        )}

        {reviewing && (
          <div className="mt-4 space-y-4">
            {drafts.map(draft => (
              <div key={draft.key} className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
                <div className="flex items-center gap-2 mb-2">
                  <input value={draft.name} maxLength={120} aria-label="Unit name" disabled={Boolean(busy)}
                    onChange={e => changeDraft(draft.key, { name: e.target.value })}
                    className="flex-1 min-w-0 rounded-lg px-2.5 py-1.5 text-[14px] font-bold" style={inputStyle} />
                  <button type="button" aria-label={`Remove ${draft.name}`} disabled={Boolean(busy)}
                    onClick={() => setDrafts(prev => prev.filter(d => d.key !== draft.key))} className="p-1.5 rounded-lg" style={{ color: 'var(--text-light)' }}>
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <StandardPicker codes={draft.codes} offered={draft.offered} catalog={catalog} known={knownStandards} disabled={Boolean(busy)}
                  onChange={(nextCodes, nextOffered) => changeDraft(draft.key, { codes: nextCodes, offered: nextOffered })} />
              </div>
            ))}
            {drafts.length === 0 && (
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>No units left. Go back to start again.</p>
            )}
          </div>
        )}

        {error && (
          <p role="alert" className="text-[13px] rounded-lg px-3 py-2 mt-4" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>{error}</p>
        )}

        {isEdit && confirmDelete && (
          <div className="rounded-xl px-3 py-3 mt-4" style={{ background: 'var(--red-bg, #FEF2F2)' }}>
            <p className="text-[13px] mb-2" style={{ color: 'var(--text-dark)' }}>
              Delete this unit? Your sheets and taught marks stay.
            </p>
            <div className="flex gap-2">
              <button type="button" onClick={removeUnit} disabled={Boolean(busy)}
                className="px-3 py-1.5 rounded-lg text-[12px] font-bold text-white disabled:opacity-50" style={{ background: 'var(--red, #B91C1C)' }}>
                {busy === 'delete' ? 'Deleting...' : 'Yes, delete it'}
              </button>
              <button type="button" onClick={() => setConfirmDelete(false)} disabled={Boolean(busy)}
                className="px-3 py-1.5 rounded-lg text-[12px] font-bold" style={{ color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                Keep it
              </button>
            </div>
          </div>
        )}

        <div className="flex items-center gap-3 mt-5">
          {mode === 'list' && !reviewing ? (
            <button type="button" onClick={draftList} disabled={Boolean(busy) || !listText.trim()}
              className="flex-1 inline-flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold text-[14px] text-white disabled:opacity-50"
              style={{ background: 'var(--coral)' }}>
              {busy === 'draft' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              {busy === 'draft' ? 'Drafting your units...' : 'Draft my units'}
            </button>
          ) : (
            <button type="button" onClick={save} disabled={!canSave}
              className="flex-1 inline-flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold text-[14px] text-white disabled:opacity-50"
              style={{ background: 'var(--coral)' }}>
              {busy === 'save' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
              {isEdit ? 'Save changes' : reviewing ? `Save ${drafts.length} ${drafts.length === 1 ? 'unit' : 'units'}` : 'Save unit'}
            </button>
          )}
          {reviewing && (
            <button type="button" disabled={Boolean(busy)} onClick={() => setDrafts(null)}
              className="px-4 py-2.5 rounded-xl font-semibold text-[14px]" style={{ color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
              Back
            </button>
          )}
          {isEdit && !confirmDelete && (
            <button type="button" disabled={Boolean(busy)} onClick={() => setConfirmDelete(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl font-semibold text-[14px]" style={{ color: 'var(--red, #B91C1C)', border: '1px solid var(--border)' }}>
              <Trash2 className="w-4 h-4" /> Delete
            </button>
          )}
          <button type="button" disabled={Boolean(busy)} onClick={onClose}
            className="px-4 py-2.5 rounded-xl font-semibold text-[14px]" style={{ color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
