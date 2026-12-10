'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, BookOpen, Check, Loader2, Minus, Plus, Search, Sparkles, Trash2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useCloseGuard } from '@/components/CloseGuard';
import { changedFrom } from '@/lib/closeGuard.mjs';
import { clampDays, hmhChoices, hmhGrade, keptPlace, lessonRows, lessonsReady, placeChoices, totalDays } from '@/lib/unitLessons.mjs';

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
export function StandardPicker({ codes, offered, onChange, catalog, known, disabled }) {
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

function Stepper({ value, label, min = 0, max = 20, disabled, onChange }) {
  return (
    <span className="inline-flex items-center rounded-lg bg-white" style={{ border: '1px solid var(--border)' }}>
      <button type="button" aria-label={`Fewer ${label}`} disabled={disabled || value <= min} onClick={() => onChange(value - 1)}
        className="w-7 h-7 inline-flex items-center justify-center disabled:opacity-35" style={{ color: 'var(--text-mid)' }}>
        <Minus className="w-3.5 h-3.5" />
      </button>
      <span className="min-w-[24px] text-center text-[13px] font-extrabold" style={{ color: 'var(--text-dark)' }} aria-live="polite">{value}</span>
      <button type="button" aria-label={`More ${label}`} disabled={disabled || value >= max} onClick={() => onChange(value + 1)}
        className="w-7 h-7 inline-flex items-center justify-center disabled:opacity-35" style={{ color: 'var(--text-mid)' }}>
        <Plus className="w-3.5 h-3.5" />
      </button>
    </span>
  );
}

/** How many lessons the unit has, what each covers and its days. */
function LessonsBox({ rows, setRows, days, disabled }) {
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2.5">
        <span id="own-unit-lesson-count" className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>How many lessons?</span>
        <Stepper value={rows.length} label="lessons" disabled={disabled} onChange={n => setRows(lessonRows(rows, n, days))} />
        {rows.length > 0 && (
          <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>{totalDays(rows)} {totalDays(rows) === 1 ? 'day' : 'days'} in all</span>
        )}
      </div>
      {rows.length > 0 && (
        <ol className="mt-2 space-y-1.5">
          {rows.map((row, index) => (
            <li key={index} className="flex items-center gap-2">
              <span className="w-[62px] flex-shrink-0 text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>Lesson {index + 1}</span>
              <input value={row.title} maxLength={160} disabled={disabled} aria-label={`What lesson ${index + 1} covers`}
                placeholder={index === 0 ? 'What it covers, like The Earth-Sun-Moon System' : 'What it covers'}
                onChange={e => setRows(rows.map((r, i) => (i === index ? { ...r, title: e.target.value } : r)))}
                className="flex-1 min-w-0 rounded-lg px-2.5 py-1.5 text-[13px]" style={inputStyle} />
              <Stepper value={clampDays(row.days)} label={`days for lesson ${index + 1}`} min={1} max={10} disabled={disabled}
                onChange={n => setRows(rows.map((r, i) => (i === index ? { ...r, days: n } : r)))} />
              <span className="text-[11px] w-[28px]" style={{ color: 'var(--text-light)' }}>{clampDays(row.days) === 1 ? 'day' : 'days'}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function PlaceSelect({ places, value, onChange, disabled }) {
  if (!places?.length) return null;
  // Now, before the unit the class is on (Phase 194): when it can't be chosen, the reason is said under the list.
  const held = places.find(place => place.id === 'now' && place.disabled && place.why);
  return (
    <div>
      <label htmlFor="own-unit-place" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>Where in the year?</label>
      <select id="own-unit-place" value={value} disabled={disabled} onChange={e => onChange(e.target.value)}
        aria-describedby={held ? 'own-unit-place-why' : undefined}
        className="w-full rounded-xl px-3 py-2 text-[14px]" style={inputStyle}>
        {places.map(place => <option key={place.id} value={place.id} disabled={Boolean(place.disabled)}>{place.label}</option>)}
      </select>
      {held && (
        <p id="own-unit-place-why" className="text-[12px] mt-1" style={{ color: 'var(--text-light)' }}>{held.label}: {held.why}</p>
      )}
    </div>
  );
}

function today() {
  const now = new Date();
  const pad = value => String(value).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/**
 * Add a unit (your own with its lessons, one from HMH, or a pasted list) or edit one. Nothing is stored until Save. In a
 * class whose lessons Lulia keeps, a unit's lessons join the plan when its turn comes (Phase 165).
 */
export default function OwnUnitsDialog({ classId, classLabel, startMode = 'one', startPlace = null, unit = null, hmh = null,
  stateLabel = 'Your state', knownStandards = {}, onClose, onSaved }) {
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

  // Its lessons and its place in the year: what the class's plan can take, as the server says.
  const [options, setOptions] = useState(null);
  const [optionsFailed, setOptionsFailed] = useState(false);
  const [rows, setRows] = useState([]);
  const [place, setPlace] = useState('');
  // What the server filled in when the window opened, so only the teacher's own changes count as not saved.
  const [loaded, setLoaded] = useState({ rows: [], place: '', hmhDays: 2 });

  // An HMH unit
  const choices = useMemo(() => hmhChoices(hmh), [hmh]);
  const [hmhKey, setHmhKey] = useState('');
  const [hmhDays, setHmhDays] = useState(2);
  const picked = choices.find(choice => choice.key === hmhKey) || null;
  const pickedGrade = picked ? hmhGrade(picked.unit, hmh?.class_grade, stateLabel) : null;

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
    let stale = false;
    const linked = unit?.calendar_id ? `&calendar_id=${encodeURIComponent(unit.calendar_id)}` : '';
    apiFetch(`/api/v1/year-plan/unit-options?class_id=${classId}&today=${today()}${linked}`)
      .then(data => {
        if (stale) return;
        setOptions(data);
        const days = data.lesson_days || 2;
        setHmhDays(days);
        const ids = (data.places || []).map(p => p.id);
        const mine = data.unit && !data.unit.written ? data.unit : null;
        const startAt = ids.includes(startPlace) ? startPlace : ids.includes(mine?.place) ? mine.place : data.default_place || ids[0] || '';
        setPlace(startAt);
        const startRows = mine ? mine.lessons.map(l => ({ title: l.title, days: l.days })) : [];
        if (mine) setRows(startRows);
        setLoaded({ rows: startRows, place: startAt, hmhDays: days });
      })
      .catch(() => { if (!stale) setOptionsFailed(true); });
    return () => { stale = true; };
  }, [classId, unit, startPlace]);

  // Where in the year? Now waits for the lessons, and a place that can't be chosen any more gives way to the default.
  const places = useMemo(() => placeChoices(options?.places, mode === 'hmh' || rows.length > 0), [options, mode, rows.length]);
  useEffect(() => {
    if (!options) return;
    const kept = keptPlace(places, place, options.default_place);
    if (kept !== place) setPlace(kept);
  }, [places, place, options]);

  // Typed, picked or drafted and not saved: closing asks first (Brian, 2026-12-09).
  // The place the window settles on by itself (Now is shut until there are lessons) is not a change.
  const openedPlace = options
    ? keptPlace(placeChoices(options.places, mode === 'hmh' || loaded.rows.length > 0), loaded.place, options.default_place)
    : loaded.place;
  const unsaved = changedFrom(
    { name: unit?.unit_name || '', about: unit?.topic || '', codes: startCodes, ...loaded, place: openedPlace, hmhKey: '', listText: '', drafts: null },
    { name, about, codes, rows, place, hmhDays, hmhKey, listText, drafts },
  );
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: isEdit ? 'your change to this unit' : 'this unit' });

  useEffect(() => {
    function onKey(event) {
      if (event.key === 'Escape' && !busy) requestClose();
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [busy, requestClose]);

  const takesLessons = Boolean(options?.can_take_lessons);
  const inPlan = Boolean(options?.unit?.written);
  const canHmh = takesLessons && choices.length > 0 && !isEdit;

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
      let result = null;
      if (mode === 'hmh') {
        result = await apiFetch('/api/v1/year-plan/hmh-units', {
          method: 'POST',
          body: JSON.stringify({ class_id: classId, unit_key: hmhKey, lesson_days: clampDays(hmhDays), place: place || null, today: today() }),
        });
      } else if (mode === 'one' && takesLessons) {
        const body = {
          class_id: classId, name: name.trim(), summary: about.trim(), standards: codes, place: place || null, today: today(),
          lessons: inPlan ? [] : rows.map(r => ({ title: r.title.trim(), days: clampDays(r.days) })),
        };
        result = await apiFetch(isEdit ? `/api/v1/year-plan/own-units/${unit.calendar_id}` : '/api/v1/year-plan/own-units', {
          method: isEdit ? 'PUT' : 'POST', body: JSON.stringify(body),
        });
      } else if (isEdit) {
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
      await onSaved(result?.said || '');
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
      await onSaved('');
    } catch (e) {
      setError(plainError(e));
      setBusy('');
    }
  }

  const reviewing = mode === 'list' && drafts !== null;
  const waitingForOptions = mode === 'one' && !options && !optionsFailed;
  const canSave = !busy && (mode === 'one'
    ? name.trim().length > 0 && !waitingForOptions && (!takesLessons || inPlan || lessonsReady(rows))
    : mode === 'hmh' ? Boolean(picked)
      : Boolean(drafts?.length) && drafts.every(d => d.name.trim().length > 0));
  const title = isEdit ? 'Edit unit' : reviewing ? 'Review your units' : 'Add a unit';
  const kindWord = options?.kind === 'hmh' ? 'HMH' : 'your calendar';
  const modes = [
    { id: 'one', label: 'My own unit', desc: 'Name it, its lessons and standards' },
    ...(canHmh ? [{ id: 'hmh', label: 'From HMH', desc: 'Any unit in your HMH book' }] : []),
    { id: 'list', label: 'Paste my list', desc: 'Lulia drafts all of them' },
  ];

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => { if (!busy) requestClose(); }}>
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
          <button type="button" aria-label="Close" disabled={Boolean(busy)} onClick={requestClose} className="p-1 rounded-lg" style={{ color: 'var(--text-mid)' }}>
            <X className="w-5 h-5" />
          </button>
        </div>

        {!isEdit && !reviewing && (
          <div className="flex gap-3 mt-4">
            {modes.map(option => (
              <button key={option.id} type="button" aria-pressed={mode === option.id} disabled={Boolean(busy)}
                onClick={() => { setMode(option.id); setError(''); }}
                className="flex-1 p-3 rounded-xl text-left"
                style={{
                  border: mode === option.id ? '2px solid var(--coral)' : '1px solid var(--border)',
                  background: mode === option.id ? 'var(--cream)' : 'white',
                }}>
                <div className="text-[13px] font-bold flex items-center gap-1.5" style={{ color: 'var(--text-dark)' }}>
                  {option.id === 'hmh' && <BookOpen className="w-3.5 h-3.5" style={{ color: '#2F6B4F' }} aria-hidden="true" />}
                  {option.label}
                </div>
                <div className="text-[11px]" style={{ color: 'var(--text-light)' }}>{option.desc}</div>
              </button>
            ))}
          </div>
        )}

        {note && mode !== 'hmh' && (
          <p className="text-[12px] rounded-lg px-3 py-2 mt-4" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>{note}</p>
        )}

        {mode === 'one' && (
          <div className="mt-4 space-y-3">
            <div>
              <label htmlFor="own-unit-name" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>Unit name</label>
              <input id="own-unit-name" value={name} maxLength={120} disabled={Boolean(busy)} onChange={e => setName(e.target.value)}
                placeholder="Module 6: Fractions" className="w-full rounded-xl px-3 py-2 text-[14px]" style={inputStyle} />
            </div>

            <div className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
              <div className="text-[13px] font-extrabold mb-2" style={{ color: 'var(--text-dark)' }}>Lessons</div>
              {waitingForOptions && <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--coral)' }} aria-label="Loading your plan" />}
              {optionsFailed && (
                <p role="alert" className="text-[12.5px]" style={{ color: 'var(--red, #B91C1C)' }}>
                  Lulia couldn&apos;t load your plan, so lessons can&apos;t be added right now. You can still save the unit and its standards.
                </p>
              )}
              {options && !takesLessons && (
                <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                  This class&apos;s lessons come from {kindWord}, so add lessons there. This unit keeps its standards.
                </p>
              )}
              {takesLessons && inPlan && (
                <div className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                  <p>Its lessons are in your plan. Tick them as you teach them, or change them with Edit pacing map.</p>
                  <ol className="mt-1 list-decimal pl-5">
                    {options.unit.lessons.map((lesson, index) => <li key={index}>{lesson.title}</li>)}
                  </ol>
                </div>
              )}
              {takesLessons && !inPlan && (
                <div className="space-y-3">
                  <LessonsBox rows={rows} setRows={setRows} days={options.lesson_days || 2} disabled={Boolean(busy)} />
                  {rows.length === 0 && (
                    <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                      {options.planned
                        ? 'With no lessons, Lulia writes them from the unit’s standards when the unit comes up.'
                        : 'With no lessons, the unit holds its standards only.'}
                    </p>
                  )}
                  {(rows.length > 0 || codes.length > 0) && (
                    <PlaceSelect places={places} value={place} onChange={setPlace} disabled={Boolean(busy)} />
                  )}
                </div>
              )}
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

        {mode === 'hmh' && !picked && (
          <div className="mt-4">
            <p className="text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
              Every unit the bookmark saved from your HMH book, whatever grade. Choose one to see its lessons.
            </p>
            <div className="space-y-1.5 max-h-[360px] overflow-y-auto pr-1">
              {choices.map(choice => {
                const grade = hmhGrade(choice.unit, hmh?.class_grade, stateLabel);
                return (
                  <button key={choice.key} type="button" onClick={() => setHmhKey(choice.key)} disabled={Boolean(busy)}
                    className="w-full flex items-center gap-2 rounded-xl px-3 py-2 text-left transition-colors hover:bg-black/5"
                    style={{ background: 'white', border: '1px solid var(--border)' }}>
                    <span className="flex-1 min-w-0">
                      <span className="block text-[13.5px] font-bold" style={{ color: 'var(--text-dark)' }}>{choice.title}</span>
                      <span className="block text-[11.5px]" style={{ color: 'var(--text-light)' }}>
                        {[choice.program, choice.group, choice.under].filter(Boolean).join(' · ')} · {choice.count} {choice.count === 1 ? 'lesson' : 'lessons'}
                      </span>
                    </span>
                    {grade?.other && <GradeTag grade={grade.grades[0]} />}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {mode === 'hmh' && picked && (
          <div className="mt-4 space-y-3">
            <div className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
              <div className="text-[15px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{picked.title}</div>
              <div className="text-[12px]" style={{ color: 'var(--text-light)' }}>{[picked.program, picked.group, picked.under].filter(Boolean).join(' · ')}</div>
              <ol className="mt-2 space-y-0.5 text-[13px]" style={{ color: 'var(--text-dark)' }}>
                {picked.unit.lessons.map(lesson => (
                  <li key={lesson.key}>{[lesson.label, lesson.title].filter(Boolean).join(': ')}</li>
                ))}
              </ol>
            </div>
            {pickedGrade && (
              <p role={pickedGrade.other ? 'alert' : 'status'} className="text-[13px] rounded-lg px-3 py-2 flex items-start gap-2"
                style={{ background: pickedGrade.other ? 'var(--amber-bg, #FEF3C7)' : 'var(--cream)', color: 'var(--text-dark)' }}>
                {pickedGrade.other && <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" style={{ color: '#B45309' }} aria-hidden="true" />}
                <span>{pickedGrade.text}</span>
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>Days for each lesson</span>
              <Stepper value={clampDays(hmhDays)} label="days for each lesson" min={1} max={10} disabled={Boolean(busy)} onChange={setHmhDays} />
              <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                {clampDays(hmhDays) * picked.count} days in all. Change one lesson later on your plan.
              </span>
            </div>
            <PlaceSelect places={places} value={place} onChange={setPlace} disabled={Boolean(busy)} />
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
              Delete this unit? Your sheets and taught marks stay{inPlan ? ', and so do its lessons in your plan' : ''}.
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
              className="action-primary flex-1 inline-flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold text-[14px]">
              {busy === 'draft' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              {busy === 'draft' ? 'Drafting your units...' : 'Draft my units'}
            </button>
          ) : mode === 'hmh' && !picked ? null : (
            <button type="button" onClick={save} disabled={!canSave}
              className="action-primary flex-1 inline-flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold text-[14px]">
              {busy === 'save' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
              {mode === 'hmh' ? (pickedGrade?.other ? 'Accept and add it' : 'Add it')
                : isEdit ? 'Save changes' : reviewing ? `Save ${drafts.length} ${drafts.length === 1 ? 'unit' : 'units'}` : 'Save unit'}
            </button>
          )}
          {(reviewing || (mode === 'hmh' && picked)) && (
            <button type="button" disabled={Boolean(busy)} onClick={() => (reviewing ? setDrafts(null) : setHmhKey(''))}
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
          <button type="button" disabled={Boolean(busy)} onClick={requestClose}
            className="px-4 py-2.5 rounded-xl font-semibold text-[14px]" style={{ color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
            Cancel
          </button>
        </div>
        {guard}
      </div>
    </div>
  );
}
