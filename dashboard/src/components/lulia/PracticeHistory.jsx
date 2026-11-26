'use client';

import {useEffect, useRef, useState} from 'react';
import {apiFetch} from '@/lib/api';
import {Quiet} from './ItemCard';
import {ScoredGoal} from '@/components/report-share/PracticeFollowup';

const providers = {
  ixl: {
    name: 'IXL',
    home: 'https://www.ixl.com/',
    guide: 'https://www.ixl.com/help-center/article/2946680/is_there_a_way_to_suggest_skills_to_students',
  },
  quill: {
    name: 'Quill',
    home: 'https://www.quill.org/teachers/classrooms/dashboard',
    diagnosticGuide: 'https://support.quill.org/en/articles/1589522-how-do-i-assign-practice-recommendation-activities',
    activityGuide: 'https://support.quill.org/en/articles/3463368-how-do-i-navigate-the-assign-activities-page',
  },
};

function ProviderInstructions({plan}) {
  const provider = providers[plan.provider];
  let instructions;
  let guide;
  if (plan.provider === 'ixl') {
    guide = provider.guide;
    instructions = 'Find the skill by name or permanent ID in Learning. Open its star menu, choose the class, and select the star beside this student. Check the selected name before recording the suggestion here.';
  } else if (plan.evidence_kind === 'diagnostic') {
    guide = provider.diagnosticGuide;
    instructions = 'In My Diagnostics, open the class diagnostic and its Practice Recommendations. Review which students and packs are checked, select this student and pack, then choose Assign activity packs and the release method.';
  } else {
    guide = provider.activityGuide;
    instructions = 'In Assign Activities, find the practice you reviewed. On Review and assign, choose the class and select this student. Check the activities and recipients before assigning the pack.';
  }
  return <div className="space-y-2">
    <p>{instructions}</p>
    <div className="flex flex-wrap gap-x-4 gap-y-2 font-semibold">
      <a className="underline" href={provider.home} target="_blank" rel="noreferrer">Open {provider.name}</a>
      <a className="underline" href={guide} target="_blank" rel="noreferrer">{provider.name} instructions</a>
    </div>
  </div>;
}

export default function PracticeHistory({classId, enabledProviders, insightProviders = enabledProviders, data, refresh, onUse, onCompare, showProviderSteps, clearProviderSteps}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const inFlight = useRef(false);
  const [handoff,setHandoff] = useState(null);
  useEffect(() => () => { clearProviderSteps?.(); },[clearProviderSteps]);

  if (!classId) return null;
  const base = '/api/v1/lulia/practice/' + encodeURIComponent(classId);
  const plans = (data?.plans || []).filter(plan => Object.hasOwn(providers, plan.provider) && enabledProviders.includes(plan.provider));
  const insights = (data?.insights || []).filter(insight => insight.provider === 'site' || insightProviders.includes(insight.provider));

  async function run(action, message) {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    setError('');
    try {
      await action();
    } catch {
      setError(message);
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  function update(path, method, body) {
    return run(async () => {
      await apiFetch(base + path, {method, body: JSON.stringify(body)});
      await refresh();
    }, 'Lulia could not confirm the update. Reload the plans to check their current status.');
  }

  return <section aria-label="Student practice plans" className="space-y-3 text-sm">
    <h3 className="font-serif text-lg">Student practice plans</h3>
    {!data ? <p role="status">Loading practice plans…</p> : <>
      {!plans.length && enabledProviders.length > 0 && <p>Save a reviewed student plan to follow up on it here.</p>}
      {plans.map(plan => {
        const provider = providers[plan.provider];
        const reported = plan.status === 'teacher_reported';
        const prepared = plan.status === 'prepared';
        return <article key={plan.id} className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-3">
          <h4 className="font-bold">{plan.student_name} · {plan.skill}</h4>
          <p>{provider.name} · {plan.practice_ref}</p>
          <p className="text-xs font-semibold">{reported ? 'Teacher confirmed in ' + provider.name : prepared ? 'Prepared in Lulia' : 'Status unavailable'}</p>
          <p className="text-xs">{plan.evidence_kind === 'diagnostic' ? 'Based on the diagnostic you reviewed.' : 'Based on the student result you reviewed.'}</p>
          {plan.baseline && <section aria-label="Growth toward saved goal" className="space-y-2">
            <h5 className="font-semibold">Growth toward the saved goal</h5>
            <ScoredGoal plan={plan} observation={plan.checks?.at(-1)}/>
            {plan.checks?.length > 1 && <details><summary className="cursor-pointer">Earlier checks</summary>
              <ul className="space-y-2">{plan.checks.slice(0,-1).map(check =>
                <li key={check.date_to}><ScoredGoal plan={plan} observation={check}/></li>)}</ul></details>}
            {!plan.checks?.length && <p>Review a later export for this learner to check the goal.</p>}
            {onCompare && <Quiet disabled={pending} onClick={() => onCompare(plan)}>Compare a later export</Quiet>}
          </section>}
          {prepared && <details className="space-y-2" onToggle={event => {
            if (!event.currentTarget.open && handoff?.id === plan.id) { clearProviderSteps?.(); setHandoff(null); }
          }}>
            <summary className="cursor-pointer font-semibold">Apply this plan in {provider.name}</summary>
            <ProviderInstructions plan={plan} />
            {showProviderSteps && <Quiet disabled={pending} onClick={() => run(async () => {
              const sent = await showProviderSteps(plan);
              setHandoff({id:plan.id,message:sent ? 'The steps are in the Chrome side panel.' :
                'Open ' + provider.name + ', click the Lulia extension, and choose this Lulia class. Then show the steps again.'});
            }, 'Could not reach Chrome. Open the Lulia extension and try again.')}>Show steps in Chrome</Quiet>}
            {handoff?.id === plan.id && <p role="status">{handoff.message}</p>}
            <Quiet disabled={pending} onClick={() => update('/plans/' + encodeURIComponent(plan.id) + '/teacher-confirmation', 'POST', {confirmed:true})}>
              {plan.provider === 'ixl' ? 'I suggested this skill in IXL' : 'I assigned this practice in Quill'}
            </Quiet>
          </details>}
          {reported && <p>Your confirmation is recorded in Lulia.</p>}
          {onUse && <Quiet disabled={pending} onClick={() => run(() => onUse(plan), 'Lulia could not start the material. Try again.')}>
            Make follow-up material
          </Quiet>}
        </article>;
      })}
      <label className="flex items-start gap-2 font-semibold">
        <input type="checkbox" checked={data.remember} disabled={pending} className="mt-1"
          onChange={event => update('/preferences', 'PUT', {remember:event.target.checked})} />
        Use my practice history for suggestions
      </label>
      <p className="text-xs">Lulia remembers the reports and plans you review, the materials you make from them, and the sites where it verifies an assignment for this class. Turning this off clears that history and keeps the plans you saved.</p>
      {data.remember && (insights.length ? <ul aria-label="Suggestions from practice history" className="list-disc space-y-2 pl-5">
        {insights.map((insight, index) => <li key={insight.provider + '-' + index}>{insight.text}</li>)}
      </ul> : <p>Suggestions will appear as you prepare and follow up on practice through Lulia.</p>)}
    </>}
    {error && <div className="space-y-2"><p role="alert">{error}</p>
      <Quiet disabled={pending} onClick={() => run(refresh, 'Lulia could not load the plans. Try again.')}>Reload plans</Quiet>
    </div>}
  </section>;
}
