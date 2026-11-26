'use client';

import { useRef, useState } from 'react';
import { apiFetch } from '@/lib/api';
import StudentPracticeReview from '@/components/report-share/StudentPracticeReview';
import { problemText } from './LuliaContext';

export default function PracticeReviewStep({classId, providers, requested, task, onSaved, plans, initialPlan}) {
  const [choice,setChoice] = useState('');
  const [error,setError] = useState('');
  const [saving,setSaving] = useState(false);
  const attempt = useRef(null);
  const busy = useRef(false);
  const provider = requested || choice || (providers.length === 1 ? providers[0] : '');
  async function saveCheck(plan, observation) {
    const id = task.state().taskId;
    await apiFetch('/api/v1/lulia/practice/' + encodeURIComponent(classId) + '/plans/' + encodeURIComponent(plan.id) + '/checks',
      {method:'POST',body:JSON.stringify(observation)});
    if (id === task.state().taskId) {
      await task.studentPlan(plan,true);
      await onSaved(task.state().phase === 'idle' || task.state().phase === 'practice_history');
    }
  }
  async function save(values) {
    if (busy.current) return false;
    busy.current = true;
    setSaving(true);
    setError('');
    const taskId = task.state().taskId;
    const key = JSON.stringify(values);
    if (attempt.current?.key !== key) attempt.current = {key,id:crypto.randomUUID()};
    try {
      const plan = await apiFetch('/api/v1/lulia/practice/' + encodeURIComponent(classId) + '/plans',{
        method:'POST',body:JSON.stringify({...values,operation_id:attempt.current.id}),
      });
      if (task.state().taskId === taskId) {
        await task.studentPlan(plan);
        await onSaved(task.state().phase === 'idle' || task.state().phase === 'practice_history');
      }
      return true;
    } catch (cause) {
      const message = problemText(cause);
      setError(typeof message === 'string' ? message : 'The plan could not be saved. Review the selection and try again.');
      return false;
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }
  if (!providers.length || (requested && !providers.includes(requested))) {
    return <p>Individual practice review is unavailable for this provider on this account.</p>;
  }
  return <section aria-label="Review student practice" className="space-y-2">
    {!requested && <label className="block">Teaching tool
      <select value={provider} onChange={e => setChoice(e.target.value)} disabled={saving} className="ml-2 rounded border p-1">
        <option value="">Choose a tool</option>
        {providers.map(id => <option key={id} value={id}>{id === 'ixl' ? 'IXL' : 'Quill'}</option>)}
      </select>
    </label>}
    {provider && <StudentPracticeReview key={provider} provider={provider} classId={classId} plans={plans} initialPlan={initialPlan}
      apiFetch={apiFetch} onCheck={saveCheck} onReview={save} />}
    {error && <p role="alert">{error}</p>}
  </section>;
}
