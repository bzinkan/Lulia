'use client';

import {useEffect,useState} from 'react';
import {apiFetch} from '@/lib/api';
import {Quiet} from './ItemCard';

const outcomes = {complete:'Review completed',verified:'Change verified on site',uncertain:'Outcome unconfirmed',
  stopped:'Stopped',blocked:'Site action unavailable'};

export default function SiteWorkHistory({classId,latestId,resultId,onUse}) {
  const [runs,setRuns] = useState(null);
  const [error,setError] = useState(false);
  const [attempt,setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    setRuns(null);
    apiFetch('/api/v1/lulia/browser-tasks/' + encodeURIComponent(classId) + '/site-work/results'+
      (resultId ? '?run_id='+encodeURIComponent(resultId) : ''),{signal:controller.signal})
      .then(response => { if (!controller.signal.aborted) setRuns(response.results || []); })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  },[classId,latestId,resultId,attempt]);
  if (error) return <p>Couldn’t load teaching-site history. <Quiet onClick={() => setAttempt(n => n + 1)}>Retry</Quiet></p>;
  if (!runs?.length) return resultId ? <p role="status">{runs?'This class has no saved result for that task.':'Opening the saved site result…'}</p> : null;
  return <section aria-label="Teaching-site history" className="space-y-2"><h3 className="font-serif text-lg">{resultId?'Saved site result':'Teaching-site history'}</h3>
    {runs.map(run => <article key={run.run_id} className="rounded-xl border border-[var(--border)] p-3">
      <h4 className="font-bold">{run.host}</h4>
      <p>{outcomes[run.status]} · {new Date(run.created_at).toLocaleDateString()}</p>
      <p>{run.summary}</p>
      {run.recommendation && <p className="mt-1">{run.recommendation}</p>}
      {['complete','verified'].includes(run.status) &&
        <Quiet onClick={() => onUse(run)}>Use this result in Create</Quiet>}
    </article>)}
  </section>;
}
