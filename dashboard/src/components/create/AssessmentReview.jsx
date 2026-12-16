'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { AlertCircle, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { assessmentLabel, FORMATS } from '@/lib/assessmentPlan.mjs';

const button = 'inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 font-semibold disabled:opacity-50';
const quantities = (count, points) => `${count} ${count === 1 ? 'question' : 'questions'} · ${points} ${points === 1 ? 'point' : 'points'}`;

export default function AssessmentReview({ assignment, review, disabled, onCheckKey, returnSearch = '' }) {
  const router = useRouter();
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => { live.current = false; };
  }, []);
  const { plan, blocked, needsReview, issues, advisories, coverage, teacherScored } = review;
  const { assignment_id: id, trust } = assignment;
  const formats = FORMATS.filter(f => plan?.formats?.includes(f.id)).map(f =>
    plan.format_counts?.[f.id] ? `${plan.format_counts[f.id]} ${f.label.toLowerCase()}` : f.label);
  const level = { easier: 'Easier', on_grade: 'On grade', challenge: 'Challenge' }[plan?.level];

  async function submit(action) {
    setBusy(action);
    setError('');
    try {
      if (action === 'check') {
        await onCheckKey(id);
      } else {
        const result = await apiFetch(`/api/v1/assignments/${id}/revise`, {
          method: 'POST', body: JSON.stringify({ action: 'regenerate', replace_in_plan: false }),
        });
        if (!result?.assignment_id) throw new Error('The new version could not be started.');
        if (live.current) router.push(`/assignments/${encodeURIComponent(result.assignment_id)}${returnSearch}`);
      }
    } catch (e) {
      setError(plainError(e, action === 'check' ? 'The key could not be checked. Try again.' : 'Could not make another version. Try again.'));
    } finally {
      setBusy('');
    }
  }

  return (
    <section aria-label="Assessment review" className="my-2 rounded-xl border p-3 text-xs leading-relaxed [overflow-wrap:anywhere]"
      style={{ background: needsReview ? 'var(--amber-bg)' : 'var(--warm-card)', borderColor: 'var(--border)', color: 'var(--text-dark)' }}>
      <div role="status" className="flex items-center gap-1 font-semibold">
        {needsReview && <AlertCircle size={15} />}
        {needsReview ? 'Needs review' : trust?.label || 'Review the answer key'}
      </div>
      {needsReview && trust?.label && !blocked && <p>{trust.label}</p>}
      {blocked && <p>Student copies and sharing are paused. Review the questions, edit as needed and recheck the key.</p>}
      {issues.length > 0 && (
        <ul className="mt-1 max-h-32 list-disc space-y-1 overflow-y-auto pl-4">
          {issues.map(line => <li key={line}>{line}</li>)}
        </ul>
      )}
      {plan && (
        <p className="mt-1">{assessmentLabel(plan.purpose)} plan · {quantities(plan.question_count, plan.total_points)} · {plan.minutes} min{level ? ` · ${level}` : ''}</p>
      )}
      {teacherScored.length > 0 && (
        <p className="mt-1 font-semibold">Score by hand · Q{teacherScored.join(', Q')}</p>
      )}
      {(coverage.length > 0 || formats.length > 0) && (
        <details className="mt-1">
          <summary className="cursor-pointer font-semibold">Skills and question formats</summary>
          {formats.length > 0 && <p>{formats.join(' · ')}</p>}
          <ul className="max-h-44 space-y-2 overflow-y-auto">
            {coverage.map(({ name, code, question_count, points, actual }) => (
              <li key={name}>
                <strong>{code ? `${code} · ` : ''}{name}</strong>
                <p>Planned {quantities(question_count, points)}</p>
                {actual && <p>Draft {quantities(actual.question_count, actual.points)}
                  {actual.questions?.length > 0 && ` (Q${actual.questions.join(', Q')})`}</p>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {advisories.length > 0 && (
        <details className="mt-1">
          <summary className="cursor-pointer font-semibold">Teaching notes ({advisories.length})</summary>
          <ul className="max-h-32 list-disc overflow-y-auto pl-4">{advisories.map(line => <li key={line}>{line}</li>)}</ul>
        </details>
      )}
      {onCheckKey && (
        <div className="mt-2 flex flex-wrap gap-2">
          {(blocked || trust?.can_check) && (
            <button type="button" className={button} disabled={disabled || !!busy} onClick={() => submit('check')}>
              {busy === 'check' && <Loader2 className="animate-spin" size={13} />}
              {busy === 'check' ? 'Checking…' : 'Recheck key'}
            </button>
          )}
          {plan && (
            <button type="button" className={button} disabled={disabled || !!busy} onClick={() => submit('version')}
              title="Use the same plan with new questions. Keep this version in place.">
              {busy === 'version' && <Loader2 className="animate-spin" size={13} />}
              {busy === 'version' ? 'Starting…' : 'Make another version'}
            </button>
          )}
        </div>
      )}
      {error && <p role="alert" className="mt-1 text-red-800">{error}</p>}
    </section>
  );
}
