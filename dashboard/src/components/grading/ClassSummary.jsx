'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { amount, leadSentence, orderedQuestions, questionList, waitingSentence } from '@/lib/classSummary.mjs';
import { evidenceMessage, skillActions, skillAdvice } from '@/lib/assessmentResults.mjs';
import { assessmentLabel } from '@/lib/assessmentPlan.mjs';
import { kindLabel } from '@/lib/materialKinds.mjs';
import { makeHref } from '@/lib/makeChoices.mjs';
import { plainError } from '@/lib/plainError.mjs';
import TomorrowPlan from './TomorrowPlan';
import styles from './ClassSummary.module.css';

const RESULTS = [
  ['right', 'right'], ['part', 'part credit'], ['wrong', 'wrong'], ['blank', 'left blank'],
  ['scored_only_zero', 'zero points, answer unavailable'],
];

function PaperLinks({ papers, question, review = false }) {
  if (!papers?.length) return null;
  return (
    <details className={styles.disclosure}>
      <summary>{review ? 'Review ' + amount(papers.length, 'affected paper') :
        papers.length === 1 ? 'See the paper' : `See the ${papers.length} papers`}</summary>
      <ul>{papers.map((p) => (
        <li key={p.submission_id}>
          <Link href={`/grades/${encodeURIComponent(p.submission_id)}#q-${p.n ?? question}`}>{p.name}</Link>
        </li>
      ))}</ul>
    </details>
  );
}

function ResultBar({ question }) {
  const parts = RESULTS.filter(([key]) => question[key] > 0);
  return (
    <span role="img" className={styles.bar} aria-label={parts.map(([key, label]) => `${question[key]} ${label}`).join(', ') || 'No scores'}>
      {parts.map(([key, label]) => <i key={key} className={styles[key]}
        style={{ flexGrow: question[key] }} title={`${question[key]} ${label}`} />)}
    </span>
  );
}

function SkillResults({ data }) {
  if (!data.skills?.length) return null;
  return (
    <section className={styles.block} aria-label="Results by skill">
      <div className={styles.sectionHead}><h4>Results by skill</h4><span>Points earned on approved papers</span></div>
      <div className={styles.skills}>
        {data.skills.map((skill) => {
          const actions = skillActions(data.class_id, data.assignment_id, skill);
          return (
            <details className={styles.skill} key={skill.questions[0]}>
              <summary>
                <span className={styles.skillTitle}>{skill.name}
                  {skill.code && skill.code !== skill.name && <small>{skill.code}</small>}
                </span>
                <span className={styles.skillCount}>{amount(skill.questions.length, 'question')} · {amount(skill.papers, 'paper')}</span>
                {skill.limited && <span className={styles.caution}>Limited evidence</span>}
                <strong>{skill.percent}%</strong>
              </summary>
              <p className={styles.detail}>{skill.earned} of {skill.possible} points earned. {skillAdvice(skill)}</p>
              <div className={styles.questionLinks}>See {skill.questions.length === 1 ? 'question' : 'questions'}
                {skill.questions.map((n) => <a key={n} href={`#result-${data.assignment_id}-${n}`}
                  aria-label={`See question ${n}`}>{n}</a>)}
              </div>
              {actions.length > 0 && <div className={styles.actions}>
                <span>For question {skill.follow_up}</span>
                {actions.map(({ label, href }) => <Link href={href} key={href} prefetch={false} className={styles.action}>{label}</Link>)}
              </div>}
            </details>
          );
        })}
      </div>
    </section>
  );
}

function Question({ question: q, compact, assignmentId }) {
  const reviewIds = new Set(q.check_papers?.map(p => p.submission_id));
  const missed = q.papers.filter(p => !reviewIds.has(p.submission_id));
  const oldKey = q.old_key > 0 && (
    <p className={styles.keyNote}>{amount(q.old_key, 'approved paper')} {q.old_key === 1 ? 'was' : 'were'} marked with the old key.
      {' '}Reopen {q.old_key === 1 ? 'it' : 'them'} to mark {q.old_key === 1 ? 'it' : 'them'} again.</p>
  );
  return (
    <article className={compact ? styles.compact : styles.question} aria-label={`Question ${q.n}`}
      id={`result-${assignmentId}-${q.n}`} tabIndex={-1}>
      <span className={styles.number}>{q.n}</span>
      <div className={styles.questionBody}>
        <div className={styles.stem}><strong>{q.text || `Question ${q.n}`}</strong>
          {q.key && <span>Answer <b>{q.key}</b></span>}{q.has_drawing && <small>Includes a drawing</small>}</div>
        {q.marked > 0 ? <div className={styles.barRow}><ResultBar question={q} /><span>
          <b>{q.right} of {q.marked} right</b>{q.part > 0 && ` · ${q.part} part credit`}
          {!compact && q.wrong > 0 && ` · ${q.wrong} wrong`}
        </span></div> : <p className={styles.detail}>No scores recorded for this question.</p>}
        {q.marked > 0 && (!compact || q.rubric) && <p className={styles.detail}>{q.earned} of {q.possible} points earned</p>}
        {!q.rubric && (q.answers.length > 0 || q.others > 0) && (
          <div className={styles.answers}><span>What students wrote</span>
            {q.answers.map((a) => <span className={styles.chip} key={a.id}><b>{a.wrote}</b> · {amount(a.students, 'student')}</span>)}
            {q.others > 0 && <span>{amount(q.others, 'other answer')}</span>}
          </div>
        )}
        {!compact && !q.checks?.length && q.answers.some((a) => a.label) && <p className={styles.detail}>
          <span className={styles.reading}>Lulia&apos;s reading</span>{' '}
          {q.answers.filter((a) => a.label).map((a) => `“${a.wrote}” — ${a.label}`).join(' · ')}
        </p>}
        {(q.blank > 0 || q.scored_only_zero > 0) && <p className={styles.detail}>
          {[q.blank > 0 && `${q.blank} left blank`, q.scored_only_zero > 0 && `${q.scored_only_zero} scored zero with no recorded answer`].filter(Boolean).join(' · ')}
        </p>}
        {q.rubric && q.criteria?.length > 0 && (
          <dl className={styles.criteria}>{q.criteria.map((c) => (
            <div key={c.label}><dt>{c.label}</dt><dd>{c.average == null ? 'No criterion scores recorded' : `${c.average} of ${c.max_points} on average`}</dd></div>
          ))}</dl>
        )}
        {q.choice_evidence?.map((choice) => (
          <p className={styles.choice} key={choice.choice}>
            <b>{choice.students} students chose {choice.choice}.</b>{' '}
            <span className={styles.reading}>Possible explanation</span> {choice.possible_reason}
          </p>
        ))}
        {q.checks?.length ? q.checks.map(check =>
          <p className={styles.keyNote} key={check.reason}>{evidenceMessage(check)}</p>) : oldKey}
      </div>
      {(reviewIds.size > 0 || ((!compact || q.old_key > 0) && missed.length > 0)) && (
        <div className={styles.paperChecks}>
          <PaperLinks papers={q.check_papers} question={q.n} review />
          <PaperLinks papers={missed} question={q.n} />
        </div>
      )}
    </article>
  );
}

function Pattern({ pattern, assignmentId, classId }) {
  const example = pattern.example;
  const line = `${amount(pattern.students, 'student')} wrote “${example.wrote}” on question ${example.n}.`;
  return (
    <article className={styles.pattern}>
      <div>
        <strong>{pattern.label || line}</strong>
        {pattern.label && <>
          <span className={styles.reading}>Lulia&apos;s reading</span>
          <p>On question {example.n}, students wrote <b>{example.wrote}</b>{example.key && <> for <b>{example.key}</b></>}.</p>
          <p className={styles.detail}>{pattern.questions.length === 1 ? 'Question' : 'Questions'} {questionList(pattern.questions)}
            {' · '}{amount(pattern.students, 'student')} did this at least once.</p>
        </>}
      </div>
      <div className={styles.actions}>
        {pattern.label && <Link className={`action-primary ${styles.action}`}
          href={makeHref(classId, { summary: assignmentId, questions: pattern.questions, pattern: pattern.id }, 'warm_up')}>
          Make a warm-up on this
        </Link>}
        <PaperLinks papers={pattern.papers} question={example.n} />
      </div>
    </article>
  );
}

function SummaryBody({ data, standalone, renderWaiting }) {
  const { look, rest } = orderedQuestions(data.questions);
  const waiting = waitingSentence(data.counted, data.waiting);
  const needsCheck = new Set(data.questions.filter(q => q.checks?.length).map(q => q.n));
  const patterns = data.patterns.filter(p => !p.questions.some(n => needsCheck.has(n)));
  const showNote = data.questions.some((q) => q.marked > 0) && !look.length && !data.patterns.length
    && !needsCheck.size && !data.followup_comparison?.gaps?.length
    && !data.skills?.some((s) => s.limited || s.old_key || s.follow_up);
  return (
    <>
      {standalone && <h2 className="text-[16px] font-bold">{data.title}</h2>}
      <div className={styles.sheetTitle}><h3 className="font-serif">How the class did</h3>
        <span>{data.purpose ? assessmentLabel(data.purpose) : kindLabel(data.kind === 'reteach' ? 'worksheet' : data.kind)}</span></div>
      {data.left_out > 0 && <p className={styles.detail}>{amount(data.left_out, 'paper')} {data.left_out === 1 ? 'was' : 'were'} left out
        {' '}because a gradebook entry covers {data.left_out === 1 ? 'it' : 'them'}.</p>}
      {data.counted > 0 ? <>
        <p className={styles.lead}>{leadSentence(data.questions, data.credit_line_percent, Boolean(waiting))}</p>
        <div className={styles.average}>
          {data.average != null && <span>{waiting ? `Average of the ${amount(data.counted, 'approved paper')}` : 'Class average'} <b>{data.average}%</b></span>}
          {data.under.length > 0 ? <details>
            <summary>{amount(data.under.length, 'student')} under {data.credit_line_percent}% · See who</summary>
            <ul>{data.under.map((s) => <li key={s.submission_id}>
              <Link href={`/grades/${encodeURIComponent(s.submission_id)}`}>{s.name} · {s.percent}%</Link>
            </li>)}</ul>
          </details> : <span>Nobody under {data.credit_line_percent}%</span>}
        </div>
      </> : <p>{data.left_out ? 'There are no remaining approved papers with question scores.' : 'Approve papers with question scores to see how the class did.'}</p>}
      {waiting && <div className={styles.waiting}><p>{waiting}</p>{renderWaiting(data)}</div>}
      <SkillResults data={data} />
      <TomorrowPlan key={`${data.class_id}:${data.assignment_id}`} data={data} />
      {showNote && <p className={styles.good}>Nothing here needs going over.</p>}
      {patterns.length > 0 && <section className={styles.block}>
        <h4>What to go over</h4>
        {patterns.map((p) => <Pattern key={p.id}
          pattern={p} assignmentId={data.assignment_id} classId={data.class_id} />)}
      </section>}
      {data.questions.length > 0 && <>
        <div className={styles.legend} aria-label="Question results">
          {RESULTS.filter(([key]) => key !== 'scored_only_zero' || data.questions.some((q) => q[key] > 0)).map(([key, label]) => (
            <span key={key}><i className={styles[key]} />{label}</span>
          ))}
        </div>
        {look.length > 0 && <section className={styles.block}>
          <div className={styles.sectionHead}><h4>Questions that need a look</h4><span>Most points lost first</span></div>
          {look.map((q) => <Question key={q.n} question={q} assignmentId={data.assignment_id} />)}
        </section>}
        {rest.length > 0 && <section className={styles.block}><h4>{look.length ? 'The other questions' : 'Question by question'}</h4>
          <div className={styles.rest}>{rest.map((q) => <Question key={q.n} question={q} assignmentId={data.assignment_id} compact />)}</div>
        </section>}
      </>}
    </>
  );
}

/** Mounted only for the opened sheet. Names are optional and arrive after the approved counts. */
export default function ClassSummary({ assignmentId, classId, standalone = false, renderWaiting }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!classId || !assignmentId) return undefined;
    const controller = new AbortController();
    const base = `/api/v1/class-summaries/${encodeURIComponent(assignmentId)}`;
    const scope = new URLSearchParams({ class_id: classId });
    const options = { signal: controller.signal };
    setData(null);
    setError(null);
    async function load() {
      const summary = await apiFetch(`${base}?${scope}`, options);
      if (controller.signal.aborted) return;
      setData(summary);
      if (summary.to_name > 0) {
        try {
          const named = await apiFetch(`${base}/names?${scope}`, { ...options, method: 'POST' });
          if (!controller.signal.aborted) setData(named);
        } catch { /* The approved counts and examples already on screen stand on their own. */ }
      }
    }
    load().catch((e) => {
      if (!controller.signal.aborted) setError(plainError(e, "Lulia couldn't load this class summary."));
    });
    return () => controller.abort();
  }, [assignmentId, classId, attempt]);

  return (
    <div className={styles.summary}>
      {error ? <div role="alert"><p>{error}</p><button className={styles.retry} type="button" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div>
        : data ? <SummaryBody data={data} standalone={standalone} renderWaiting={renderWaiting} />
          : <p role="status">Loading the class summary…</p>}
    </div>
  );
}
