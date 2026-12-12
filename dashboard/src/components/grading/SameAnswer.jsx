'use client';

import Link from 'next/link';
import { useRef, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { paperCount, undoMessage } from '@/lib/sameAnswer.mjs';

export const markButton = 'inline-flex rounded-lg border border-[var(--border)] px-2.5 py-1.5 font-bold text-[var(--text-dark)] hover:bg-[var(--warm-card)] disabled:opacity-50';

export function PaperLinks({ papers, number }) {
  return <ul className="flex flex-wrap gap-x-3 gap-y-1 mt-1.5">
    {papers.map((paper) => <li key={paper.submission_id}>
      <Link className="underline font-semibold" href={'/grades/' + paper.submission_id + (number == null ? '' : '#q-' + number)}>
        {paper.name}
      </Link>
    </li>)}
  </ul>;
}

export function useSameAnswerAction(onChanged) {
  const request = useRef(null);
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function act(path, body) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      let result;
      try {
        result = await apiFetch(path, { method: 'POST', ...(body && { body: JSON.stringify(body) }) });
      } catch (err) {
        if (err.status === 409) await onChanged().catch(() => {});
        setError(plainError(err, "Lulia couldn't save the group mark. Try again."));
        return;
      }
      request.current = null;
      if (!body) setNotice(undoMessage(result));
      try {
        await onChanged();
      } catch (err) {
        setError(plainError(err, "The change was saved. Reload the papers to see the latest marks."));
      }
      return result;
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function give(anchor, preview, points, mode) {
    const signature = [anchor, preview, points, mode].join('|');
    if (request.current?.signature !== signature) {
      request.current = { signature, id: window.crypto.randomUUID() };
    }
    return act('/api/v1/grades/' + anchor + '/same', { spread_id: request.current.id, preview, points, mode });
  }

  return { busy, error, notice, give, undo: (id) => act('/api/v1/grade-spreads/' + id + '/undo') };
}

export default function SameAnswer({ grade, offer, dismiss, disabled, onChanged }) {
  const [showNames, setShowNames] = useState(false);
  const { busy, error, notice, give, undo } = useSameAnswerAction(onChanged);
  const { question_number: number, student_response: written, same } = grade;
  const spread = same?.spread;
  const papers = spread?.papers || same?.papers || [];
  const canApply = Boolean(same?.preview);
  const flagged = !grade.teacher_override && (grade.needs_review || grade.decided_by === 'none');
  if (!error && !notice && !spread && !(papers.length && (flagged || canApply))) return null;

  const draftKept = grade.ai_points != null && Number(grade.ai_points) === Number(grade.points_earned);
  const score = (spread?.points ?? Number(grade.points_earned)) + ' of ' + Number(grade.points_possible);
  const kept = spread?.kept_yours ?? same?.kept_yours ?? 0;
  const unsure = spread?.unsure ?? same?.unsure ?? 0;
  return (
    <section className="mt-3 rounded-xl border border-[var(--border)] p-2.5 text-[13px] text-[var(--text-mid)]"
      style={{ background: spread ? 'var(--green-bg)' : canApply && offer ? 'var(--amber-bg)' : 'var(--warm-card)' }}>
      {spread ? (
        <div className="flex flex-wrap items-center gap-2">
          <p role="status"><b>{score}</b> on {paperCount(spread.changed)}.
            {spread.ready_now > 0 && <> {paperCount(spread.ready_now)} became ready to approve.</>}</p>
          <button type="button" className={markButton} disabled={busy || disabled} onClick={() => undo(spread.spread_id)}>Undo</button>
        </div>
      ) : papers.length > 0 && (
        <>
          <p>{canApply && offer
            ? <>{draftKept ? "You kept Lulia's " : 'You gave '}{score}. Give the same mark to the {paperCount(papers.length)} with this answer?</>
            : <><b>{papers.length} other {papers.length === 1 ? 'paper has' : 'papers have'}</b> the same answer{written ? <> ({written})</> : ' (blank)'}.</>}</p>
          {canApply && <div className="flex flex-wrap gap-2 mt-2">
            <button type="button" className={offer ? 'action-primary px-3 py-1.5 text-[13px]' : markButton}
              disabled={busy || disabled}
              onClick={async () => {
                const result = await give(grade.grade_id, same.preview, Number(grade.points_earned), 'paper');
                if (result) dismiss();
              }}>
              {offer ? 'Give the same mark' : 'Give them ' + score + ' too'}
            </button>
            {offer && <button type="button" className={markButton} disabled={busy} onClick={dismiss}>Only this paper</button>}
          </div>}
        </>
      )}
      {papers.length > 0 && <button type="button" className="underline font-bold mt-1.5" aria-expanded={showNames}
        onClick={() => setShowNames((value) => !value)}>{showNames ? 'Hide the names' : 'See whose'}</button>}
      {showNames && <PaperLinks papers={papers} number={number} />}
      {kept > 0 && <p className="mt-1">{paperCount(kept)} with your earlier {kept === 1 ? 'mark was' : 'marks were'} left as {kept === 1 ? 'it was' : 'they were'}.</p>}
      {unsure > 0 && <p className="mt-1">{paperCount(unsure)} with a similar reading still {unsure === 1 ? 'needs' : 'need'} a check on the paper.</p>}
      {notice && <p role="status" className="mt-1 font-semibold">{notice}</p>}
      {error && <p role="alert" className="mt-1 font-semibold text-[var(--coral)]">{error}</p>}
    </section>
  );
}
