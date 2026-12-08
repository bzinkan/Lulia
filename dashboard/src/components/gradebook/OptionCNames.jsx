'use client';
// Names OptionC spells another way. The 🟧 Lulia bookmark could not find some students on an OptionC grades page and
// handed over their names and the page's (lib/optioncNames.mjs). Lulia asks whether each near spelling is the same
// student, writes its own class list the gradebook's way on the teacher's press, and tells the bookmark to fill those
// scores. A student keeps their papers, marks and scan codes: only the spelling changes.
import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Check, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { useLulia } from '@/components/lulia/LuliaContext';
import { fillMessage, spellingPayload, spellingQuestions } from '@/lib/optioncNames.mjs';
import { plainError } from '@/lib/plainError.mjs';

const list = (items) => (items.length < 3 ? items.join(' and ') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`);
const quiet = { background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' };

export default function OptionCNames({ handed, nonce, reply }) {
  const { classes } = useClassContext();
  const lulia = useLulia();
  const [classId, setClassId] = useState(() => (classes.some((c) => c.class_id === handed.classId) ? handed.classId : ''));
  const [students, setStudents] = useState(null);
  const [failed, setFailed] = useState(null);
  const [answers, setAnswers] = useState({});          // student_id: true (same student) or false
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(null);              // the questions agreed to, once saved
  const [attempt, setAttempt] = useState(0);

  // The classes may arrive after the bookmark's hand-over does.
  useEffect(() => {
    if (!classId && classes.some((c) => c.class_id === handed.classId)) setClassId(handed.classId);
  }, [classes]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!classId) return undefined;
    let live = true;
    setStudents(null); setFailed(null); setAnswers({}); setError(null);
    apiFetch(`/api/v1/classes/${classId}/students`)
      .then((d) => { if (live) setStudents(d.students); })
      .catch((e) => { if (live) setFailed(plainError(e, "Lulia couldn't read this class's list. Nothing was changed.")); });
    return () => { live = false; };
  }, [classId, attempt]);

  const found = useMemo(() => (students ? spellingQuestions(students, handed.missing, handed.page) : null), [students, handed]);
  const cls = classes.find((c) => c.class_id === classId);
  const agreed = (found?.questions || []).filter((q) => answers[q.student_id] === true);
  const waiting = (found?.questions || []).filter((q) => answers[q.student_id] === undefined);

  async function save() {
    setSaving(true); setError(null);
    try {
      // The list as it is now, so nothing else on it is put back to what this page first read.
      const fresh = (await apiFetch(`/api/v1/classes/${classId}/students`)).students;
      const body = spellingPayload(fresh, agreed);
      if (!body) throw new Error('changed');
      await apiFetch(`/api/v1/classes/${classId}/students`, { method: 'PUT', body: JSON.stringify(body) });
      // The OptionC tab may be gone by now: the class list is saved all the same.
      try { reply(fillMessage(nonce, agreed)); } catch { /* nothing to fill */ }
      setDone(agreed);
      lulia?.refresh?.();
    } catch (e) {
      setError(e?.message === 'changed' ? 'The class list changed while this was open. Click the bookmark in OptionC again.'
        : plainError(e, "Lulia couldn't save the class list. Nothing was changed."));
    }
    setSaving(false);
  }

  if (done) {
    return (
      <div className="mt-3 space-y-3" role="status">
        <p>
          <Check className="inline w-4 h-4 mr-1" style={{ color: 'var(--sage)' }} aria-hidden="true" />
          Lulia&apos;s class list now says <strong>{list(done.map((q) => q.official))}</strong>, the way OptionC does.
          Their papers and grades are still theirs.
        </p>
        <p>
          Go back to your OptionC tab: {done.length === 1 ? 'that score is' : 'those scores are'} filled in, shaded yellow.
          Check {done.length === 1 ? 'it' : 'them'}, then press <strong>Save Grades</strong>.
        </p>
        <Link href={`/classes/${classId}?tab=students`} className="inline-block font-bold text-[var(--coral)] underline">Open the class list</Link>
      </div>
    );
  }

  return (
    <div className="mt-3 space-y-4">
      <p>
        OptionC&apos;s page did not have <strong>{list(handed.missing)}</strong>. Lulia looked for a name on that page
        spelled nearly the same.
      </p>
      <label className="block text-sm font-bold">
        Lulia class
        <select className="mt-1 block w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2"
          value={classId} onChange={(event) => setClassId(event.target.value)}>
          <option value="">Choose a class</option>
          {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
        </select>
      </label>

      {classId && failed && (
        <div role="alert" className="space-y-2">
          <p>{failed}</p>
          <button type="button" className="rounded-xl px-3 py-2 text-sm font-bold" style={quiet} onClick={() => setAttempt((n) => n + 1)}>Try again</button>
        </div>
      )}
      {classId && !failed && !found && <p role="status"><Loader2 className="inline w-4 h-4 animate-spin mr-1" aria-hidden="true" />Reading the class list…</p>}

      {found && found.questions.map((q) => (
        <div key={q.student_id} className="rounded-xl p-3 space-y-2" style={{ background: '#FFF8E6', border: '1px solid #E8D3A0' }}>
          <p>OptionC has <strong>{q.school}</strong>, and your class list has <strong>{q.name}</strong>. Same student?</p>
          <div role="radiogroup" aria-label={`Is ${q.school} the same student as ${q.name}?`} className="flex flex-wrap gap-2">
            <button type="button" role="radio" aria-checked={answers[q.student_id] === true}
              className={answers[q.student_id] === true ? 'action-primary rounded-xl px-3 py-1.5 text-sm font-bold' : 'rounded-xl px-3 py-1.5 text-sm font-bold'}
              style={answers[q.student_id] === true ? undefined : quiet}
              onClick={() => setAnswers((a) => ({ ...a, [q.student_id]: true }))}>Yes, same student</button>
            <button type="button" role="radio" aria-checked={answers[q.student_id] === false}
              className="rounded-xl px-3 py-1.5 text-sm font-bold"
              style={answers[q.student_id] === false ? { ...quiet, border: '2px solid var(--text-mid)', color: 'var(--text-dark)' } : quiet}
              onClick={() => setAnswers((a) => ({ ...a, [q.student_id]: false }))}>No, different students</button>
          </div>
          {answers[q.student_id] === true && <p className="text-sm">Lulia will spell it <strong>{q.official}</strong>, as OptionC does.</p>}
          {answers[q.student_id] === false && <p className="text-sm">Left as it is.</p>}
        </div>
      ))}

      {found && found.unplaced.length > 0 && (
        <p className="text-sm">
          No name on that page is close to <strong>{list(found.unplaced)}</strong>. If the school lists{' '}
          {found.unplaced.length === 1 ? 'this student' : 'them'} under another name, change it on{' '}
          <Link href={`/classes/${classId}?tab=students`} className="font-bold text-[var(--coral)] underline">the class list</Link>.
        </p>
      )}
      {found && found.unknown.length > 0 && (
        <p className="text-sm">
          <strong>{list(found.unknown)}</strong> {found.unknown.length === 1 ? 'is' : 'are'} not on {cls?.name || 'this class'}&apos;s
          list. If the scores were copied from another class, choose that class above.
        </p>
      )}

      {error && <p role="alert" className="text-sm" style={{ color: '#8A2416' }}>{error}</p>}
      {found && found.questions.length > 0 && (
        <div className="space-y-1.5">
          <button type="button" disabled={saving || waiting.length > 0 || agreed.length === 0} onClick={save}
            className="action-primary rounded-xl px-4 py-2 text-sm font-bold inline-flex items-center gap-1.5 disabled:opacity-60">
            {saving && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
            {agreed.length > 1 ? `Correct these ${agreed.length} names in Lulia` : 'Correct the name in Lulia'}
          </button>
          <p className="text-[12.5px]" style={{ color: 'var(--text-light)' }}>
            {waiting.length > 0 ? 'Answer each one first.'
              : agreed.length === 0 ? 'Nothing to change: Lulia keeps its spelling.'
                : 'Only the spelling changes. Each student keeps their papers, grades and scan codes, and OptionC fills their score.'}
          </p>
        </div>
      )}
    </div>
  );
}
