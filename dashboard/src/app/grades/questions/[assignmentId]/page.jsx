'use client';

import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useSearchParams } from 'next/navigation';
import { useItemClass } from '@/components/ClassContext';
import { PaperLinks, markButton, useSameAnswerAction } from '@/components/grading/SameAnswer';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { MAX_APPROVE_BATCH, groupMarkOptions, paperCount } from '@/lib/sameAnswer.mjs';

const card = 'rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-4 sm:p-5';

function AnswerGroup({ group, number, busy, give, undo }) {
  const [names, setNames] = useState(false);
  const [custom, setCustom] = useState('');
  const spread = group.spread;
  return (
    <li className="rounded-xl border border-[var(--border)] p-3"
      style={{ background: spread ? 'var(--green-bg)' : 'var(--warm-card)' }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-52 space-y-1">
          <p className="font-bold break-words">{group.wrote || <em className="font-normal">Blank</em>}</p>
          {group.work.length > 0 && <ol aria-label="Typed steps" className="list-decimal ml-5 break-words">
            {group.work.map((line, i) => <li key={i}>{line}</li>)}
          </ol>}
          <p className="text-[var(--text-mid)]">
            {spread ? <b>{spread.points} of {Number(group.possible)} on </b> : null}
            {paperCount(group.papers.length)}
            {' '}
            {group.papers.length === 1
              ? <Link className="font-bold underline" href={'/grades/' + group.papers[0].submission_id + '#q-' + number}>Open the paper</Link>
              : <button type="button" className="font-bold underline" aria-expanded={names} onClick={() => setNames(!names)}>
                {names ? 'Hide the names' : 'See whose'}
              </button>}
          </p>
          {names && <PaperLinks papers={group.papers} number={number} />}
          {!spread && <p className="break-words text-[var(--text-mid)]">
            {group.draft != null ? "Lulia's draft is " + Number(group.draft) + ' of ' + Number(group.possible) + '. ' : 'The draft marks differ. '}
            {group.why}
          </p>}
        </div>
        {spread ? (
          <button type="button" className={markButton} disabled={busy} onClick={() => undo(spread.spread_id)}>Undo</button>
        ) : <div className="flex flex-wrap gap-1.5 items-start">
          {groupMarkOptions(group.possible, group.draft).map(({ points, label, suggested }) => (
            <button type="button" key={points} disabled={busy}
              className={markButton + (suggested ? ' !border-dashed !border-[var(--teal)]' : '')}
              title={suggested ? 'Keep the draft mark' : undefined}
              onClick={() => give(group.anchor, group.preview, points, 'group')}>{label}</button>
          ))}
          <form className="flex gap-1 items-center" onSubmit={(e) => {
            e.preventDefault();
            if (custom !== '') give(group.anchor, group.preview, Number(custom), 'group');
          }}>
            <input type="number" min="0" max={Number(group.possible)} step="any" value={custom} disabled={busy}
              onChange={(e) => setCustom(e.target.value)} aria-label={'Custom points for question ' + number}
              className="w-16 border border-[var(--border)] rounded-lg px-2 py-1.5" />
            <button className={markButton} disabled={busy || custom === ''}>Give points</button>
          </form>
        </div>}
      </div>
    </li>
  );
}

function QuestionReview() {
  const { assignmentId } = useParams();
  const classId = useSearchParams().get('class');
  const address = classId ? '/api/v1/review-questions/' + assignmentId + '?class_id=' + encodeURIComponent(classId) : null;
  const loadSequence = useRef(0);
  const [view, setView] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [selected, setSelected] = useState(null);
  const [approving, setApproving] = useState(false);
  const approvalInFlight = useRef(false);
  const [approvalNotice, setApprovalNotice] = useState('');
  const [approvalError, setApprovalError] = useState('');

  const load = useCallback(async () => {
    const seq = ++loadSequence.current;
    setLoadError('');
    try {
      if (!address) throw new Error('Open question review from the sheet in its class.');
      const data = await apiFetch(address);
      if (seq === loadSequence.current) setView({ address, data });
    } catch (error) {
      if (seq === loadSequence.current) setLoadError(plainError(error, "Lulia couldn't load the waiting papers."));
      throw error;
    }
  }, [address]);

  useEffect(() => {
    setSelected(null);
    setApprovalNotice('');
    setApprovalError('');
    load().catch(() => {});
    return () => { loadSequence.current += 1; };
  }, [load]);

  const data = view?.address === address ? view?.data : null;
  useItemClass(data && classId);
  const { busy, error, notice, give, undo } = useSameAnswerAction(load);
  const ready = data?.ready.slice(0, MAX_APPROVE_BATCH) || [];
  async function approveReady() {
    if (approvalInFlight.current || !ready.length) return;
    approvalInFlight.current = true;
    setApproving(true);
    setApprovalError('');
    setApprovalNotice('');
    try {
      const result = await apiFetch('/api/v1/submissions/approve', {
        method: 'POST', body: JSON.stringify({ submission_ids: ready }),
      });
      const skipped = result.skipped.length;
      setApprovalNotice(paperCount(result.approved.length) + ' approved.'
        + (skipped ? ' ' + paperCount(skipped) + ' still need individual review.' : ''));
      await load();
    } catch (error) {
      setApprovalError(plainError(error, "Lulia couldn't finish approving those papers. Try again."));
    } finally {
      approvalInFlight.current = false;
      setApproving(false);
    }
  }

  const question = data?.questions.find((item) => item.n === selected)
    || data?.questions.find((item) => item.marks_left > 0)
    || data?.questions[0];
  const index = question ? data.questions.indexOf(question) : -1;
  const marks = data ? data.marks_given + data.marks_left : 0;
  const disabled = busy || approving;
  function giveHere(...args) {
    setSelected(question.n);
    give(...args);
  }

  return <main className="max-w-[1100px] mx-auto space-y-3.5 text-[13px] text-[var(--text-dark)]">
    <Link href="/grades?view=review" className="font-bold underline">← Review</Link>
    {loadError && <div className={card} role="alert">
      <p>{loadError}</p>
      {address && <button type="button" className={markButton + ' mt-2'} onClick={() => load().catch(() => {})}>Try again</button>}
    </div>}
    {!data && !loadError && <p role="status">Loading the waiting papers…</p>}
    {data && <>
      <header className={card + ' flex flex-wrap items-center justify-between gap-3'}>
        <div>
          <h1 className="text-2xl font-bold">{data.title}</h1>
          <p className="text-[var(--text-mid)]">{paperCount(data.waiting)} waiting</p>
        </div>
        <nav className="flex flex-wrap gap-2 items-center" aria-label="Review method">
          {data.first_id && <Link className={markButton} href={'/grades/' + data.first_id}>Paper by paper</Link>}
          <span className="rounded-lg bg-[var(--amber-bg)] px-2.5 py-1.5 font-bold" aria-current="page">Question by question</span>
        </nav>
      </header>
      <section className={card} aria-label="Review progress">
        {error && <p role="alert" className="mb-2 font-semibold text-[var(--coral)]">{error}</p>}
        {approvalError && <p role="alert" className="mb-2 font-semibold text-[var(--coral)]">{approvalError}</p>}
        {notice && <p role="status" className="mb-2 font-semibold">{notice}</p>}
        {approvalNotice && <p role="status" className="mb-2 font-semibold">{approvalNotice}</p>}
        {data.marks_left > 0 ? <p role="status">
          <b>{data.marks_given} of {marks} marks given.</b> Together they cover {data.answers} answers.
        </p> : <>
          <p role="status"><b>{data.waiting ? 'Group review is complete.' : 'All caught up.'}</b>
            {ready.length > 0 && <> {paperCount(data.ready.length)} ready to approve.</>}
          </p>
          {ready.length > 0 && <button type="button" className="action-primary mt-2 px-3 py-2" disabled={disabled || Boolean(loadError)}
            onClick={approveReady}>Approve the {ready.length} ready</button>}
          {data.on_paper.length > 0 && <div className="mt-2">
            <p>{paperCount(data.on_paper.length)} still {data.on_paper.length === 1 ? 'needs' : 'need'} individual review.</p>
            <PaperLinks papers={data.on_paper} />
          </div>}
        </>}
      </section>
      {question && <section className={card + ' space-y-3'}>
        <nav className="flex flex-wrap gap-2" aria-label="Questions">
          {data.questions.map((item) => <button key={item.n} type="button" className={markButton + ' flex-col items-start'}
            aria-current={question.n === item.n ? 'step' : undefined}
            style={question.n === item.n ? { background: 'var(--amber-bg)' } : undefined}
            onClick={() => setSelected(item.n)}>
            Question {item.n}
            <small className="font-normal">{item.marks_left ? item.marks_left + ' to mark' : item.on_paper.length ? 'Check the papers' : 'Done'}</small>
          </button>)}
        </nav>
        <h2 className="font-bold text-lg break-words">{question.n}. {question.text || 'Question'}</h2>
        {question.key && <p className="break-words">Key <b>{question.key}</b></p>}
        <ul className="space-y-2">
          {question.groups.map((group) => <AnswerGroup key={group.spread?.spread_id || group.anchor} group={group}
            number={question.n} busy={disabled || Boolean(loadError)} give={giveHere} undo={undo} />)}
        </ul>
        {question.settled.length > 0 && <details>
          <summary className="cursor-pointer font-bold">See answers already settled</summary>
          <ul className="mt-2 space-y-2">{question.settled.map((group) => <AnswerGroup key={group.anchor} group={group}
            number={question.n} busy={disabled || Boolean(loadError)} give={giveHere} undo={undo} />)}</ul>
        </details>}
        {question.on_paper.length > 0 && <ul className="space-y-1 text-[var(--text-mid)]" aria-label="Review on the paper">
          {question.on_paper.map((paper) => <li key={paper.submission_id}>
            <Link className="font-bold underline" href={'/grades/' + paper.submission_id + '#q-' + question.n}>{paper.name}</Link>
            {' '}{paper.why}
          </li>)}
        </ul>}
        <div className="flex flex-wrap justify-between gap-2">
          {index > 0 && <button type="button" className={markButton} onClick={() => setSelected(data.questions[index - 1].n)}>
            ← Question {data.questions[index - 1].n}
          </button>}
          {index < data.questions.length - 1 && <button type="button" className={markButton + ' ml-auto'} onClick={() => setSelected(data.questions[index + 1].n)}>
            Next question →
          </button>}
        </div>
      </section>}
    </>}
  </main>;
}

export default function QuestionsPage() {
  return <Suspense fallback={<p role="status">Loading the waiting papers…</p>}><QuestionReview /></Suspense>;
}
