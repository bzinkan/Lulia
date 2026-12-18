'use client';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useClassContext } from '@/components/ClassContext';
import { apiFetch } from '@/lib/api';
import { evidenceMessage, skillActions } from '@/lib/assessmentResults.mjs';
import { amount, summaryAddress } from '@/lib/classSummary.mjs';
import { queuePlanningNote } from '@/lib/integrationHandoff.mjs';
import { planningChoices, tomorrowPreview, responseComparison } from '@/lib/tomorrowPlan.mjs';
import styles from './ClassSummary.module.css';

function EvidenceGaps({ result, assignmentId }) {
  if (!result.gaps?.length) {
    return <p className={styles.detail}>Both assessments need the same skill and standard, with at least two questions and five approved papers per question.</p>;
  }
  return (
    <div>
      <strong>Before comparing results</strong>
      <ul className={styles.detail}>
        {result.gaps.map((gap, index) => (
          <li key={index}>
            <b>{gap.side === 'before' ? 'Original assessment' : 'Exit ticket'}</b> · {evidenceMessage(gap)}
            {gap.side === 'after' && gap.n > 0 &&
              <> <a className={styles.origin} href={`#result-${assignmentId}-${gap.n}`}>See question {gap.n}</a></>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Comparison({ result, assignmentId }) {
  if (!result) return null;
  const rows = responseComparison(result);
  return (
    <section className={styles.plan} aria-label="Follow-up results">
      <h4>{result.skill ? 'Following up on ' + result.skill : 'Follow-up results'}</h4>
      <Link className={styles.origin} href={summaryAddress(result.assignment_id)}>Original results · Question {result.question_number}</Link>
      {rows ? <>
        <dl className={styles.comparison}>
          {rows.map((row, index) => (
            <div key={index}>
              <dt>{index === 0 ? 'Original assessment' : 'Exit ticket'}</dt>
              <dd className={styles.ratio}>
                <b>{row.percent}%</b> of responses earned full credit
                <span className={styles.track} aria-hidden="true">
                  <span style={{ width: (100 * row.full_credit / row.marked) + '%' }} />
                </span>
              </dd>
              <dd>{row.full_credit} of {row.marked} responses</dd>
              <dd className={styles.detail}>{row.papers} approved papers · {row.questions} questions</dd>
            </div>
          ))}
        </dl>
        <p className={styles.detail}>
          {result.complete_on_both != null && <><b>{amount(result.complete_on_both, 'student')}</b> had scores on every compared question in both assessments.{' '}</>}
          Each bar counts responses. Different questions or students can affect the percentages.
        </p>
      </> : <EvidenceGaps result={result} assignmentId={assignmentId} />}
    </section>
  );
}

function Plan({ data, skill, teacherId }) {
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const pending = useRef(null);
  const router = useRouter();
  useEffect(() => () => pending.current?.abort(), []);

  async function check(approve) {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setProblem('');
    const params = new URLSearchParams({
      class_id: data.class_id, assignment_id: data.assignment_id, question_number: skill.follow_up,
    });
    try {
      const response = await apiFetch(`/api/v1/lulia/insights?${params}`, { signal: controller.signal });
      if (controller.signal.aborted) return;
      const checked = tomorrowPreview(data, skill, response);
      if (!checked || (approve && preview?.note !== checked.note)) {
        setPreview(null);
        setProblem('The results changed or the skill could not be verified. Reopen these results before planning.');
      } else if (!approve) {
        setPreview(checked);
      } else if (queuePlanningNote(teacherId, data.class_id, checked.note)) {
        router.push('/next-week');
      } else {
        setProblem('Another suggestion is waiting. Review it in Week Plan first.');
      }
    } catch {
      if (!controller.signal.aborted) setProblem('Couldn’t check the latest approved papers. Please try again.');
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <>
      <p className={styles.detail}>
        {skill.earned} of {skill.possible} points across {skill.questions.length} questions on {skill.papers} approved papers.
        {' '}<a className={styles.origin} href={`#result-${data.assignment_id}-${skill.follow_up}`}>Review question {skill.follow_up}</a>
      </p>
      {!preview ? <button type="button" className={`action-primary ${styles.action}`} disabled={busy}
        onClick={() => check(false)}>Plan tomorrow from these results</button> : <>
        <h4>Tomorrow’s 12-minute review</h4>
        <ol className={styles.steps}>{preview.steps.map(([time, step]) =>
          <li key={time}><b>{time}</b><span>{step}</span></li>)}</ol>
        <p className={styles.detail}>Only “{preview.focus}” and these steps go into your editable planning note. Nothing is assigned.</p>
        <div className={styles.actions}>
          <button type="button" className={`action-primary ${styles.action}`} disabled={busy}
            onClick={() => check(true)}>Add to Week Plan</button>
          <button type="button" className={styles.retry} disabled={busy}
            onClick={() => { setPreview(null); setProblem(''); }}>Close preview</button>
        </div>
        <div className={styles.actions}>
          <span className={styles.detail}>Preview in Create</span>
          {skillActions(data.class_id, data.assignment_id, skill).map(({ label, href }) =>
            <Link key={href} className={styles.origin} href={href} prefetch={false}>{label}</Link>)}
        </div>
      </>}
      {busy && <p role="status">Checking approved papers…</p>}
      {problem && <p role="alert">{problem}</p>}
    </>
  );
}

export default function TomorrowPlan({ data }) {
  const { activeClassId, teacherId } = useClassContext();
  const eligible = planningChoices(data);
  const [selected, setSelected] = useState(null);
  if (!teacherId || activeClassId !== data.class_id) return null;
  const skill = eligible.find(s => s.follow_up === selected) || eligible[0];
  return (
    <>
      <Comparison result={data.followup_comparison} assignmentId={data.assignment_id} />
      {!skill && !data.followup_comparison && data.skills?.some(s => s.needs_look) &&
        <p className={styles.detail}>Review these scores before planning for the class. A suggestion needs a repeated difficulty and at least two questions on the same skill, each with five approved papers scored against the current key.</p>}
      {skill && <section className={styles.plan} aria-label="Plan tomorrow">
        {eligible.length > 1 ? <label>Choose a skill
          <select value={skill.follow_up} onChange={event => setSelected(Number(event.target.value))}>
            {eligible.map(s => <option key={s.follow_up} value={s.follow_up}>{s.name} · Question {s.follow_up}</option>)}
          </select>
        </label> : <h4>{skill.name}</h4>}
        <Plan key={`${teacherId}:${skill.follow_up}:${skill.planning_evidence}`} data={data} skill={skill} teacherId={teacherId} />
      </section>}
    </>
  );
}
