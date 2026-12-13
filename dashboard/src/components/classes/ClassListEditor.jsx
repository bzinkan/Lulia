'use client';
import GoogleIcon from '@/components/GoogleIcon';
import { useEffect, useRef, useState } from 'react';
import { CheckCircle, ListOrdered, Loader2, Plus, Trash2, UserMinus, Users } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { apiError } from '@/components/calendar/calendarShared';
import { connectAndReturn, googleRequest, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';
import {
  answerQuestion, mergeClassroom, movedNumbers, nameChanged, nameKey, newRow, putBack, renumber, rowKey, saveHolds, savePayload, toRow,
} from '@/lib/classList.mjs';
import { useLulia } from '@/components/lulia/LuliaContext';
import { useLeaveGuard } from '@/components/ClassContext';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 16, boxShadow: '0 4px 16px var(--shadow)' };
const heading = { fontFamily: "'DM Serif Display', serif", color: 'var(--text-dark)' };
const ghost = {
  background: 'transparent', color: 'var(--text-mid)', border: '1px solid var(--border)', borderRadius: 12,
  padding: '8px 12px', fontWeight: 700, fontSize: 13, display: 'inline-flex', alignItems: 'center', gap: 6,
};
const primary = {
  borderRadius: 12, padding: '9px 14px', fontWeight: 700, fontSize: 13,
  display: 'inline-flex', alignItems: 'center', gap: 6,
};
const note = { background: '#FFF8E6', border: '1px solid #E8D3A0', borderRadius: 12, color: 'var(--text-dark)' };
const link = { color: 'var(--coral)', fontWeight: 800 };
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const label = (r) => r.display_name.trim() || `#${r.class_number}`;

/** The class list: a number for each student, and a name if the teacher wants one. Renumbering, removing everyone and
 * updating from Google Classroom change this draft only; Save list saves it, and every student keeps their record. */
export default function ClassListEditor({ classId, onSaved }) {
  const [rows, setRows] = useState(null);
  const [removed, setRemoved] = useState([]);       // taken off in this draft, to put back before saving
  const [questions, setQuestions] = useState([]);   // a Classroom name nearly one of the list's: same child?
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [classroom, setClassroom] = useState(null); // { canRead } when a Classroom course is linked here
  const [updating, setUpdating] = useState(false);
  const [notice, setNotice] = useState('');
  const [ordering, setOrdering] = useState(false);
  const [shown, setShown] = useState(null);         // the row the hold line just jumped to, lit for a moment
  const rowEls = useRef([]);
  const questionsEl = useRef(null);
  const shownTimer = useRef(null);
  const lulia = useLulia();
  useLeaveGuard(dirty, () => window.confirm('Leave this class list without saving your changes?'));

  function show(students) {
    setRows(students.map(toRow));
    setRemoved([]);
    setQuestions([]);
    setDirty(false);
  }
  function loadRows() {
    return apiFetch(`/api/v1/classes/${classId}/students`).then((d) => { show(d.students); return d.students; });
  }

  useEffect(() => () => clearTimeout(shownTimer.current), []);

  useEffect(() => {
    if (!classId) return;
    setRows(null);
    setNotice('');
    loadRows().catch((e) => setError(apiError(e)));
  }, [classId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Offer the linked Classroom course's students, when there is one.
  useEffect(() => {
    if (!classId) return undefined;
    let active = true;
    (async () => {
      const providers = await loadGoogleProviders();
      const state = providers.classroom;
      if (!state?.enabled || !state.connected) return;
      const data = await googleRequest('/sources').catch(() => ({ sources: [] }));
      const linked = (data.sources || []).some((s) => s.provider === 'classroom' && s.class_id === classId);
      if (!active || !linked) return;
      setClassroom({ canRead: Boolean(state.can_read_rosters) });
      // Back from Google after allowing class lists: finish the update that was asked for.
      if (takeResume((r) => r.action === 'copy-class-lists' && r.classId === classId)) updateFromClassroom(true);
    })().catch(() => {});
    return () => { active = false; };
  }, [classId]); // eslint-disable-line react-hooks/exhaustive-deps

  function change(next) { setRows(next); setDirty(true); }

  async function updateFromClassroom(allowed = classroom?.canRead) {
    setError(null);
    setNotice('');
    if (!allowed) {
      await connectAndReturn('classroom', { roster: true, resume: { action: 'copy-class-lists', classId } })
        .catch((e) => setError(integrationError(e).message));
      return;
    }
    setUpdating(true);
    try {
      const data = await googleRequest(`/classroom/class-lists/${classId}`);
      const people = data.students || [];
      if (!people.length) {
        setNotice('The linked Google Classroom course has no students yet, so the list was left as it is.');
      } else {
        const merged = mergeClassroom(rows || [], people, removed);
        const back = merged.restored.length - merged.questions.filter((q) => merged.restored.some((r) => rowKey(r) === q.key)).length;
        const already = people.length - merged.added.length - back - merged.questions.length - merged.tooMany;
        change(merged.rows);
        setRemoved((r) => [...r.filter((x) => !merged.restored.includes(x)), ...merged.removed]);
        setQuestions(merged.questions);
        const parts = already ? [`${plural(already, 'student')} already on your list`] : [];
        if (back) parts.push(`${back} back on the list with their own papers and grades`);
        if (merged.added.length) parts.push(`${merged.added.length} added (${merged.added.join(', ')})`);
        if (merged.removed.length) parts.push(`${merged.removed.length} not in Classroom, taken off (${merged.removed.map(label).join(', ')})`);
        if (merged.questions.length) parts.push(`${plural(merged.questions.length, 'name')} to check at the top of the list`);
        if (merged.tooMany) parts.push(`${merged.tooMany} did not fit (99 numbers at most)`);
        setNotice(`Google Classroom has ${plural(people.length, 'student')}: ${parts.join('; ')}. Nothing changes until you press Save list.`);
      }
    } catch (e) {
      setError(integrationError(e).message);
    }
    setUpdating(false);
  }

  function update(i, patch) { change(rows.map((row, j) => (j === i ? { ...row, ...patch } : row))); }
  function addRows(n) {
    let next = rows.reduce((m, x) => Math.max(m, Number(x.class_number) || 0), 0);
    change([...rows, ...Array.from({ length: n }, () => newRow(++next))].filter((x) => x.class_number <= 99));
  }
  function takeOff(i) {
    const row = rows[i];
    change(rows.filter((_, j) => j !== i));
    if (row.student_id) setRemoved((r) => [...r, row]);
    setQuestions((q) => q.filter((x) => x.key !== rowKey(row)));
  }
  function removeEveryone() {
    setRemoved((r) => [...r, ...rows.filter((x) => x.student_id)]);
    setQuestions([]);
    change([]);
    setNotice('');
  }
  function putBackAll() {
    change(removed.reduce((list, row) => putBack(list, row), rows));
    setRemoved([]);
  }
  function putBackOne(row) {
    change(putBack(rows, row));
    setRemoved((r) => r.filter((x) => x !== row));
  }
  function answer(q, same) {
    const next = answerQuestion(rows, removed, q, same);
    change(next.rows);
    setRemoved(next.removed);
    setQuestions((list) => list.filter((x) => x !== q));
  }
  function order(how) {
    change(renumber(rows, how));
    setOrdering(false);
  }

  // The hold line's jump: bring the row into view (the list scrolls in its own box) and put the cursor where the answer goes.
  function showHold(hold) {
    const el = hold.row < 0 ? questionsEl.current : rowEls.current[hold.row];
    if (!el) return;
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    const target = { who: 'input[type="radio"]', number: 'input[type="number"]', question: 'button' }[hold.focus];
    el.querySelector(target)?.focus({ preventScroll: true });
    setShown(hold.row);
    clearTimeout(shownTimer.current);
    shownTimer.current = setTimeout(() => setShown(null), 2000);
  }

  async function save() {
    setSaving(true); setError(null);
    try {
      const d = await apiFetch(`/api/v1/classes/${classId}/students`, { method: 'PUT', body: JSON.stringify(savePayload(rows)) });
      show(d.students);
      setNotice('');
      onSaved?.(d.students);
      lulia?.refresh?.();
    } catch (e) { setError(apiError(e)); }
    setSaving(false);
  }

  const holds = rows ? saveHolds(rows, questions) : [];
  const moved = rows ? movedNumbers(rows) : [];
  // A student off the list whose name is on it again gets their own record back when it is saved.
  const onList = new Set((rows || []).map((r) => nameKey(r.display_name)).filter(Boolean));
  const leaving = removed.filter((r) => r.student_id && !onList.has(nameKey(r.display_name)));

  return (
    <div style={card} className="p-5">
      <div className="flex items-center justify-between mb-1">
        <h2 className="text-[20px] flex items-center gap-2" style={heading}><Users className="w-5 h-5" style={{ color: 'var(--teal)' }} /> Class list</h2>
        <span className="text-xs" style={{ color: 'var(--text-light)' }}>{rows ? plural(rows.length, 'student') : ''}</span>
      </div>
      <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
        Each student has a class number. Names are optional: a class can run on numbers alone. A student keeps their
        papers and grades when their number changes.
      </p>
      {rows === null ? (
        <Loader2 className="w-5 h-5 animate-spin" style={{ color: 'var(--coral)' }} />
      ) : (
        <>
          {questions.length > 0 && (
            <ul ref={questionsEl} className="mb-3 space-y-1.5 rounded-xl"
              style={{ background: shown === -1 ? '#FCE9C8' : 'transparent', transition: 'background 0.4s' }}>
              {questions.map((q) => (
                <li key={q.key} className="flex flex-wrap items-center gap-2 px-3 py-2 text-sm" style={note}>
                  <span>Google Classroom has <b>{q.classroom}</b>, and your list has <b>{q.name}</b>. Same student?</span>
                  <button type="button" className="action-primary px-2.5 py-1 rounded-lg text-[12.5px] font-extrabold" onClick={() => answer(q, true)}>
                    Yes, same student
                  </button>
                  <button type="button" style={{ ...ghost, padding: '4px 10px', fontSize: 12.5 }} onClick={() => answer(q, false)}>
                    No, different students
                  </button>
                </li>
              ))}
            </ul>
          )}
          {rows.length === 0 && (
            <p className="text-sm mb-2" style={{ color: 'var(--text-light)' }}>No students on the list.</p>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-[420px] overflow-y-auto pr-1">
            {rows.map((r, i) => (
              <div key={r.student_id || `new-${i}`} ref={(el) => { rowEls.current[i] = el; }} className="rounded-xl"
                style={{ background: shown === i ? '#FCE9C8' : 'transparent', transition: 'background 0.4s' }}>
                <div className="flex items-center gap-2">
                  <input
                    aria-label="Class number" type="number" min="0" max="99" value={r.class_number}
                    onChange={(e) => update(i, { class_number: e.target.value })}
                    className="w-16 rounded-xl px-2 py-2 text-sm text-center outline-none"
                    style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
                  />
                  <input
                    aria-label="Name (optional)" value={r.display_name} placeholder="Name (optional)" maxLength={80}
                    onChange={(e) => update(i, { display_name: e.target.value })}
                    className="flex-1 min-w-0 rounded-xl px-3 py-2 text-sm outline-none"
                    style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
                  />
                  <button aria-label="Remove student" onClick={() => takeOff(i)} className="p-2" style={{ color: 'var(--text-light)' }}>
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
                {r.student_id && r.saved_number != null && Number(r.class_number) !== r.saved_number && r.class_number !== '' && (
                  <p className="text-[11.5px] mt-0.5 ml-1" style={{ color: 'var(--text-light)' }}>was #{r.saved_number}</p>
                )}
                {nameChanged(r) && (
                  <div role="radiogroup" aria-label={`Is ${r.display_name.trim()} the same student as ${r.saved_name}?`} className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-1 ml-[72px] text-xs" style={{ color: 'var(--text-mid)' }}>
                    <label className="flex items-center gap-1"><input type="radio" name={`who-${i}`} checked={r.who === 'same'} onChange={() => update(i, { who: 'same' })} /> Same student, new spelling</label>
                    <label className="flex items-center gap-1"><input type="radio" name={`who-${i}`} checked={r.who === 'new'} onChange={() => update(i, { who: 'new' })} /> New student</label>
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <button style={ghost} onClick={() => addRows(1)}><Plus className="w-4 h-4" /> Add a student</button>
            {rows.length === 0 && <button style={ghost} onClick={() => addRows(25)}>Number 1 to 25</button>}
            {rows.length > 1 && (
              <span className="relative">
                <button style={ghost} aria-expanded={ordering} onClick={() => setOrdering(!ordering)}>
                  <ListOrdered className="w-4 h-4" /> Renumber 1 to {rows.length}
                </button>
                {ordering && (
                  <span role="menu" className="absolute left-0 top-full mt-1 z-10 flex flex-col p-1 rounded-xl text-sm min-w-[230px]"
                    style={{ background: 'white', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' }}>
                    <button role="menuitem" className="text-left px-3 py-2 rounded-lg hover:bg-[var(--warm-bg)]" onClick={() => order('order')}>
                      In the order they are now
                    </button>
                    <button role="menuitem" className="text-left px-3 py-2 rounded-lg hover:bg-[var(--warm-bg)]" onClick={() => order('last')}>
                      A to Z by last name
                    </button>
                  </span>
                )}
              </span>
            )}
            {classroom && (
              <button style={ghost} disabled={updating || (dirty && !classroom.canRead)}
                title={dirty && !classroom.canRead ? 'Save your changes first: Google asks for permission on its own page' : undefined}
                onClick={() => updateFromClassroom()}>
                {updating ? <Loader2 className="w-4 h-4 animate-spin" /> : <GoogleIcon product="classroom" size={18} />} Update from Google Classroom
              </button>
            )}
            {rows.length > 0 && (
              <button style={ghost} onClick={removeEveryone}><UserMinus className="w-4 h-4" /> Remove everyone</button>
            )}
            <button className="action-primary" style={primary} disabled={!dirty || saving || holds.length > 0} onClick={save}
              aria-describedby={dirty && holds.length > 0 ? 'save-list-hold' : undefined}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />} Save list
            </button>
          </div>
          {dirty && holds.length > 0 && (
            <p id="save-list-hold" className="text-[13px] mt-2" style={{ color: 'var(--text-mid)' }}>
              To save:{' '}
              <button type="button" style={{ ...link, textAlign: 'left' }} onClick={() => showHold(holds[0])}>{holds[0].text}</button>
              {holds.length > 1 && <> (then {plural(holds.length - 1, 'more thing')})</>}
            </p>
          )}
          {dirty && (moved.length > 0 || leaving.length > 0) && (
            <div className="mt-3 px-3 py-2 text-[13px] space-y-1" style={note}>
              {moved.length > 0 && (
                <p>
                  {plural(moved.length, 'student gets', 'students get')} a new number when you save. Their papers and grades
                  stay theirs. On a master or spare copy, where students fill in their number, they use the new one.
                </p>
              )}
              {leaving.length > 0 && (
                <p>
                  {plural(leaving.length, 'student comes', 'students come')} off the list when you save
                  {leaving.length <= 6 ? <> ({leaving.map((r) => (
                    <span key={rowKey(r)}>{r !== leaving[0] && ', '}{label(r)}{' '}
                      <button type="button" style={link} onClick={() => putBackOne(r)}>put back</button></span>
                  ))})</> : null}. Their papers and grades stay in Lulia, and they come back with them if you add them again
                  by the same name.{' '}
                  {leaving.length > 1 && <button type="button" style={link} onClick={putBackAll}>Put them all back</button>}
                </p>
              )}
            </div>
          )}
        </>
      )}
      {notice && <p role="status" className="text-sm mt-2" style={{ color: 'var(--text-mid)' }}>{notice}</p>}
      {error && <p className="text-sm mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}
