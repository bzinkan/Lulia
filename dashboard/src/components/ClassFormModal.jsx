'use client';
import { useState, useEffect, useRef } from 'react';
import { X, Loader2 } from 'lucide-react';
import { plainError } from '@/lib/plainError.mjs';
import { defaultClassName } from '@/lib/classNames.mjs';
import { ACCOMMODATION_OPTIONS } from '@/lib/plannerVariants';
import { CLASS_GRADES as GRADES, CLASS_SUBJECTS as SUBJECTS } from '@/lib/courseLinks';
import { useCloseGuard } from '@/components/CloseGuard';
import { changedFrom } from '@/lib/closeGuard.mjs';

export default function ClassFormModal({ existingClass, onSubmit, onClose }) {
  const [name, setName] = useState('');
  const [gradeLevel, setGradeLevel] = useState('4');
  const [subject, setSubject] = useState('Mathematics');
  const [customSubject, setCustomSubject] = useState('');
  const [period, setPeriod] = useState('');
  const [schoolYear, setSchoolYear] = useState('2026-2027');
  // Class-level accommodation defaults — preselected for every new work
  // order in the planner refiner. Creating a brand-new class skips this
  // section; teachers set it later via Edit Class.
  const [defaultAccommodations, setDefaultAccommodations] = useState([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const isEdit = !!existingClass;

  // What the window opened with, so only the teacher's own changes ask before closing.
  const startSubject = existingClass?.subject || 'Mathematics';
  const known = SUBJECTS.includes(startSubject);
  const startForm = isEdit ? {
    name: existingClass.name || '', gradeLevel: existingClass.grade_level || '4', subject: known ? startSubject : 'Other',
    customSubject: known ? '' : startSubject, period: existingClass.period || '', schoolYear: existingClass.school_year || '2026-2027',
    defaultAccommodations: Array.isArray(existingClass.default_accommodations) ? existingClass.default_accommodations : [],
  } : {
    name: defaultClassName('4', 'Mathematics'), gradeLevel: '4', subject: 'Mathematics', customSubject: '', period: '',
    schoolYear: '2026-2027', defaultAccommodations: [],
  };
  const unsaved = changedFrom(startForm, { name, gradeLevel, subject, customSubject, period, schoolYear, defaultAccommodations });
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: isEdit ? 'your changes to this class' : 'this class' });

  useEffect(() => {
    if (existingClass) {
      setName(existingClass.name || '');
      setGradeLevel(existingClass.grade_level || '4');
      const subj = existingClass.subject || 'Mathematics';
      if (SUBJECTS.includes(subj)) {
        setSubject(subj);
      } else {
        setSubject('Other');
        setCustomSubject(subj);
      }
      setPeriod(existingClass.period || '');
      setSchoolYear(existingClass.school_year || '2026-2027');
      setDefaultAccommodations(
        Array.isArray(existingClass.default_accommodations)
          ? existingClass.default_accommodations
          : []
      );
    }
  }, [existingClass]);

  // The name follows the grade and subject until the teacher types their own. Before Phase 141 grade 1 was offered
  // "1th Grade", and the name stopped following as soon as it held the word Grade.
  const offered = useRef('');
  useEffect(() => {
    if (isEdit) return;
    const next = defaultClassName(gradeLevel, subject === 'Other' ? customSubject : subject);
    if (name.trim() === '' || name === offered.current) { offered.current = next; setName(next); }
  }, [gradeLevel, subject, customSubject]); // eslint-disable-line react-hooks/exhaustive-deps

  async function handleSubmit(e) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const finalSubject = subject === 'Other' ? customSubject : subject;
      const payload = {
        name: name.trim(),
        grade_level: gradeLevel,
        subject: finalSubject,
        period: period.trim() || null,
        school_year: schoolYear,
      };
      // Only send defaults on edit; the create endpoint doesn't accept the
      // field, and teachers can configure accommodations once the class
      // exists. Omitting it on create avoids a silent 400 from the backend.
      if (isEdit) payload.default_accommodations = defaultAccommodations;
      await onSubmit(payload);
      onClose();
    } catch (err) {
      setError(plainError(err, "Lulia couldn't save this class. Try again in a moment."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 100,
    }} onClick={requestClose}>
      <div style={{
        background: 'white', borderRadius: 16, width: '100%', maxWidth: 440,
        padding: 24, boxShadow: '0 8px 32px rgba(0,0,0,0.15)',
        margin: '0 16px',
      }} onClick={e => e.stopPropagation()}>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
          <h2 style={{ fontFamily: "'DM Serif Display', serif", fontSize: 20, color: '#1C1917' }}>
            {isEdit ? 'Edit Class' : 'Create a Class'}
          </h2>
          <button onClick={requestClose} aria-label="Close" style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#A8A29E', padding: 4 }}>
            <X style={{ width: 20, height: 20 }} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          {/* Grade + Subject row */}
          <div style={{ display: 'flex', gap: 12, marginBottom: 14 }}>
            <div style={{ flex: 1 }}>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 4 }}>Grade Level</label>
              <select value={gradeLevel} onChange={e => setGradeLevel(e.target.value)}
                style={{ width: '100%', padding: '8px 10px', borderRadius: 10, border: '1px solid #E7E5E4', fontSize: 13, fontFamily: "'DM Sans'", outline: 'none' }}>
                {GRADES.map(g => <option key={g} value={g}>Grade {g}</option>)}
              </select>
            </div>
            <div style={{ flex: 2 }}>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 4 }}>Subject</label>
              <select value={subject} onChange={e => setSubject(e.target.value)}
                style={{ width: '100%', padding: '8px 10px', borderRadius: 10, border: '1px solid #E7E5E4', fontSize: 13, fontFamily: "'DM Sans'", outline: 'none' }}>
                {SUBJECTS.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </div>

          {/* Custom subject */}
          {subject === 'Other' && (
            <div style={{ marginBottom: 14 }}>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 4 }}>Custom Subject</label>
              <input value={customSubject} onChange={e => setCustomSubject(e.target.value)} placeholder="e.g., Computer Science"
                style={{ width: '100%', padding: '8px 10px', borderRadius: 10, border: '1px solid #E7E5E4', fontSize: 13, fontFamily: "'DM Sans'", outline: 'none' }} />
            </div>
          )}

          {/* Class name */}
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 4 }}>Class Name</label>
            <input value={name} onChange={e => setName(e.target.value)} placeholder="e.g., 5th Grade Science - Period 3" required
              style={{ width: '100%', padding: '8px 10px', borderRadius: 10, border: '1px solid #E7E5E4', fontSize: 13, fontFamily: "'DM Sans'", outline: 'none' }} />
          </div>

          {/* Period + School Year row */}
          <div style={{ display: 'flex', gap: 12, marginBottom: 20 }}>
            <div style={{ flex: 1 }}>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 4 }}>Period (optional)</label>
              <input value={period} onChange={e => setPeriod(e.target.value)} placeholder="e.g., 3rd"
                style={{ width: '100%', padding: '8px 10px', borderRadius: 10, border: '1px solid #E7E5E4', fontSize: 13, fontFamily: "'DM Sans'", outline: 'none' }} />
            </div>
            <div style={{ flex: 1 }}>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 4 }}>School Year</label>
              <input value={schoolYear} onChange={e => setSchoolYear(e.target.value)}
                style={{ width: '100%', padding: '8px 10px', borderRadius: 10, border: '1px solid #E7E5E4', fontSize: 13, fontFamily: "'DM Sans'", outline: 'none' }} />
            </div>
          </div>

          {/* Accommodation defaults — only in edit mode. Creating a class
              skips this; teachers usually set it after they know their
              roster. Pre-selections flow into every planner refiner so
              class-wide accommodations don't need to be re-ticked per day. */}
          {isEdit && (
            <div style={{ marginBottom: 16, paddingTop: 12, borderTop: '1px solid #E7E5E4' }}>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#78350F', marginBottom: 6 }}>
                Default Accommodations <span style={{ fontWeight: 400, color: '#A8A29E' }}>(applied to every new lesson)</span>
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                {ACCOMMODATION_OPTIONS.map(opt => {
                  const checked = defaultAccommodations.includes(opt.id);
                  return (
                    <label
                      key={opt.id}
                      style={{
                        display: 'flex', alignItems: 'center', gap: 6,
                        padding: '6px 8px', borderRadius: 8, cursor: 'pointer',
                        background: checked ? '#FFF7ED' : 'transparent',
                        border: `1px solid ${checked ? opt.color : '#E7E5E4'}`,
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          setDefaultAccommodations(prev =>
                            prev.includes(opt.id)
                              ? prev.filter(v => v !== opt.id)
                              : [...prev, opt.id]
                          );
                        }}
                        style={{ accentColor: opt.color }}
                      />
                      <span style={{ width: 8, height: 8, borderRadius: '50%', background: opt.color, flexShrink: 0 }} />
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#1C1917' }}>{opt.label}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {/* Error */}
          {error && <div style={{ fontSize: 12, color: '#EF4444', marginBottom: 12, padding: '8px 12px', background: '#FEF2F2', borderRadius: 8 }}>{error}</div>}

          {/* Buttons */}
          <div style={{ display: 'flex', gap: 10 }}>
            <button type="button" onClick={requestClose}
              style={{ flex: 1, padding: '10px 0', borderRadius: 10, border: '1px solid #E7E5E4', background: 'white', cursor: 'pointer', fontSize: 13, fontFamily: "'DM Sans'", color: '#78716C' }}>
              Cancel
            </button>
            <button className="action-primary" type="submit" disabled={saving || !name.trim()}
              style={{ flex: 2, padding: '10px 0', borderRadius: 10, border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 600, fontFamily: "'DM Sans'", display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6 }}>
              {saving && <Loader2 style={{ width: 14, height: 14 }} className="animate-spin" />}
              {isEdit ? 'Save Changes' : 'Create Class'}
            </button>
          </div>
        </form>
        {guard}
      </div>
    </div>
  );
}
