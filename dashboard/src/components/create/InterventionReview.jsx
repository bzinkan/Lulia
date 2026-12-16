'use client';

import { useState } from 'react';
import Link from 'next/link';
import MaterialIcon from '@/components/create/MaterialIcon';
import { summaryAddress } from '@/lib/classSummary.mjs';
import { insightEvidence } from '@/lib/gradingInsight.mjs';
import { INTERVENTIONS } from '@/lib/makeChoices.mjs';

export default function InterventionReview({ review, busy, error, Cost, onCreate, onRetry, onDismiss }) {
  const [selected, setSelected] = useState(null);
  const template = selected || review?.request.template_id;
  const choice = INTERVENTIONS.find(item => item.id === template);
  const result = review?.insight;
  const problem = review ? review.problem : 'Open Grades in the current class and choose a material again.';

  return (
    <section className="cw-panel cw-chat text-sm" aria-labelledby="cw-review-heading">
      <h1 id="cw-review-heading"><MaterialIcon kind="worksheet" />Practice from class results</h1>
      {!result && !problem && <p className="cw-intro" role="status">Checking approved results…</p>}
      {problem && <p className="my-4" role="alert">{problem}</p>}
      {result && <>
        <p className="cw-intro break-words">{result.title} · Version {result.version || 1} · Question {result.question_number}</p>
        <div className="my-4 grid gap-2 rounded-xl border border-[var(--border)] bg-[var(--cream)] p-4 break-words">
          <h2 className="text-base font-bold">{result.focus}</h2>
          {result.standard_code && <p>{result.standard_code}</p>}
          <p>{insightEvidence(result)}</p>
          {result.question_text && result.question_text !== result.focus && <details>
            <summary className="cw-link">Original question</summary>
            <p className="mt-2 whitespace-pre-wrap">{result.question_text}</p>
          </details>}
        </div>
        <h2 className="font-bold">What would help next?</h2>
        <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3" role="group" aria-label="What to make">
          {INTERVENTIONS.map(item => (
            <button key={item.id} type="button" className="cw-kind" aria-pressed={template === item.id}
              disabled={busy} onClick={() => setSelected(item.id)}>
              <MaterialIcon kind={item.id} />
              <strong>{item.label}</strong>
              <span>{item.hint}</span>
            </button>
          ))}
        </div>
        <p className="my-3">Lulia will create new questions in a separate thread for you to review.</p>
        <Cost template={template} label={choice.label} />
      </>}
      {error && <p role="alert" className="mt-3">{error}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {result && <button type="button" className="action-primary rounded-full px-4 py-2 font-bold" disabled={busy} onClick={() => onCreate(template)}>
          {busy ? 'Generating…' : `Generate ${choice.label.toLowerCase()}`}
        </button>}
        {review?.problem && <button type="button" className="cw-button" onClick={onRetry}>Check again</button>}
        {!busy && <Link href={review ? summaryAddress(review.request.summary_id) : '/grades'} className="cw-link">Back to Grades</Link>}
        <button type="button" className="cw-link" disabled={busy} onClick={onDismiss}>Back to Create</button>
      </div>
    </section>
  );
}
