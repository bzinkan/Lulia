'use client';

import { useEffect, useRef, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import {
  answerSpacePatch, answerSpaces, printSizePatch, savedSpaceEdit, worksheetColumns, worksheetColumnsPatch, worksheetPrintSizes,
  slideIntros, slideIntroPatch, slideSpaces, slideSpacePatch,
} from '@/lib/practicePreferences.mjs';
import { useClassContext } from './ClassContext';
import { WorksheetLayoutSelect } from './PracticePreferences';

const patches = {
  answer_space: answerSpacePatch,
  worksheet_print_size: printSizePatch,
  worksheet_columns: worksheetColumnsPatch,
  student_slide_intro: slideIntroPatch,
  student_slide_space: slideSpacePatch,
};

function useSaveLayout(classId, field = 'answer_space') {
  const { refreshClasses } = useClassContext();
  // A slow save from a previous class must never change the visible class's summary.
  const current = useRef(classId);
  useEffect(() => {
    current.current = classId;
    return () => { current.current = null; };
  }, [classId]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  async function save(value, onSaved) {
    const patch = patches[field](classId, value);
    if (saving || !patch) return;
    setSaving(true);
    setError('');
    try {
      const result = await apiFetch('/api/v1/next-week/class-settings', {
        method: 'PUT', body: JSON.stringify(patch),
      });
      if (result?.[field] !== value) {
        setError('Couldn’t confirm this class default. Check Week Plan and try again.');
        return;
      }
      if (current.current === classId) onSaved(value);
      await refreshClasses();
    } catch (err) {
      setError(plainError(err, 'Couldn’t save this class default. Try again.'));
    } finally {
      setSaving(false);
    }
  }
  return { save, saving, error, clearError: () => setError('') };
}

export function ClassAnswerSpace(props) {
  return <ClassLayoutDefault {...props} field="answer_space" label="Answer space" options={answerSpaces}>
    For open responses on new practice worksheets. Extra space can add pages. Existing materials stay the same.
  </ClassLayoutDefault>;
}

export function ClassPrintSize(props) {
  return <ClassLayoutDefault {...props} field="worksheet_print_size" label="Print size" options={worksheetPrintSizes}>
    Enlarge directions and questions on new practice worksheets. This can add pages. Individual print supports still apply.
  </ClassLayoutDefault>;
}

export function ClassSlideIntro(props) {
  return <ClassLayoutDefault {...props} field="student_slide_intro" label="Student slide introduction" options={slideIntros}>
    Choose how new student decks begin. Required readings and data stay with the questions. Teaching slides and existing decks stay the same.
  </ClassLayoutDefault>;
}

export function ClassSlideSpace(props) {
  return <ClassLayoutDefault {...props} field="student_slide_space" label="Student slide answer space" options={slideSpaces}>
    Give students more room to type where the question and pictures allow. Guided math steps and existing decks stay the same.
  </ClassLayoutDefault>;
}

export function ClassWorksheetColumns(props) {
  return <ClassLayoutDefault {...props} field="worksheet_columns" label="Question layout" options={worksheetColumns}>
    Automatic layout pairs short questions where they fit. One question per row gives students the full width of the page and can add pages. Applies to new practice worksheets and their keys.
  </ClassLayoutDefault>;
}

function ClassLayoutDefault({ classId, saved, onSaved, disabled, field, label, options, children }) {
  const [draft, setDraft] = useState(null);
  const [note, setNote] = useState('');
  const { save, saving, error, clearError } = useSaveLayout(classId, field);
  const changed = draft !== null && draft !== saved;

  function commit(value) {
    setNote('');
    save(value, choice => {
      onSaved?.(choice);
      setDraft(null);
      setNote(choice === 'normal' ? 'Class default removed.' : 'Saved for this class.');
    });
  }

  return <fieldset disabled={disabled || saving} className="mt-4 min-w-0 border-t border-[var(--border)] pt-4 text-[13px] text-[var(--text-dark)]">
    <WorksheetLayoutSelect label={`${label} for this class`} options={options} value={draft ?? saved}
      onChange={value => { setDraft(value); setNote(''); clearError(); }} />
    <p className="mt-2 leading-relaxed text-[var(--text-mid)]">{children}</p>
    <div className="mt-3 flex flex-wrap items-center gap-3">
      <button type="button" className="action-primary rounded-xl px-3 py-2 font-bold" disabled={!changed || saving} onClick={() => commit(draft)}>
        {saving ? 'Saving…' : `Save ${label.toLowerCase()}`}
      </button>
      {saved !== 'normal' && <button type="button" className="py-2 underline" onClick={() => commit('normal')}>
        Remove default
      </button>}
    </div>
    {error ? <p role="alert" className="mt-2">{error}</p> :
      <p role="status" className="mt-2">{note || (changed && 'Changes are not saved yet.')}</p>}
  </fieldset>;
}

// Like the version notice, carry one suggestion across navigation. The only
// stored value is an option ID. A new version never writes a class preference.
const offerKey = (teacher, room, version) => `lulia.space.offer.${teacher}.${room}.${version}`;

export function offerAnswerSpace(teacherId, body, original, version) {
  const space = savedSpaceEdit(body, original, version);
  if (!teacherId || !space) return;
  try {
    window.sessionStorage.setItem(offerKey(teacherId, body.class_id, version), space);
  } catch { /* the worksheet is saved even if storage is unavailable */ }
}

export function RememberAnswerSpace({ teacherId, assignment, disabled }) {
  const { activeClass } = useClassContext();
  const classId = assignment?.class_id;
  const version = assignment?.assignment_id;
  const { save, saving, error } = useSaveLayout(classId);
  const [offer, setOffer] = useState(null);
  const [done, setDone] = useState(false);
  const key = teacherId && teacherId === assignment?.teacher_id && classId && classId === activeClass?.class_id
    && version && assignment.status === 'complete' && assignment.output_template_id === 'worksheet'
    && !assignment.trust?.release_blocked && offerKey(teacherId, classId, version);

  useEffect(() => {
    if (!key) return;
    try {
      const space = window.sessionStorage.getItem(key);
      if (!space) return;
      window.sessionStorage.removeItem(key);
      if (answerSpacePatch(classId, space)) setOffer({ key, space });
    } catch { /* no suggestion */ }
  }, [key, classId]);

  if (!key || offer?.key !== key) return null;
  const removing = offer.space === 'normal';
  if (done) return <p role="status" className="my-2 text-sm font-semibold text-[var(--text-dark)]">
    {removing ? 'Removed the answer space default' : 'Saved this answer space'} for {activeClass.name}.
  </p>;
  if (offer.space === (activeClass.template_prefs?.answer_space || 'normal')) return null;

  return <div className="my-2 rounded-xl border border-[var(--border)] bg-[var(--cream)] p-4 text-sm text-[var(--text-dark)]">
    <p className="font-bold">{answerSpaces[offer.space]} · {activeClass.name}</p>
    <p className="mt-1 leading-relaxed">This edit applies just once. {removing
      ? 'Remove the class default to use standard space on new practice worksheets.'
      : 'You can also use this space for open responses on new practice worksheets. This can add pages.'}</p>
    <div className="mt-3 flex flex-wrap items-center gap-3">
      <button type="button" className="action-secondary rounded-xl px-3 py-2 font-bold" disabled={saving} onClick={() => setOffer(null)}>Apply just this once</button>
      <button type="button" className="action-primary rounded-xl px-3 py-2 font-bold" disabled={saving || disabled}
        onClick={() => save(offer.space, () => setDone(true))}>
        {saving ? 'Saving…' : removing ? 'Remove class default' : 'Remember for this class'}
      </button>
    </div>
    {error && <p role="alert" className="mt-2">{error}</p>}
  </div>;
}
