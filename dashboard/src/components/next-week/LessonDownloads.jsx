'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { Download, Loader2, LockKeyhole, RefreshCw } from 'lucide-react';
import { apiFetch, apiRequest, sessionEpoch } from '@/lib/api';
import { packContents, packEndpoint, packError, packName, packReviewDays } from '@/lib/lessonDownloads.mjs';

function ReviewList({ info }) {
  // Local organization only. Mount afresh when the pack, class or review changes.
  const [checked, setChecked] = useState(new Set());
  const days = packReviewDays(info);
  const total = days.reduce((sum, group) => sum + group.items.length, 0);
  if (!total && !info.support_copies) return null;
  function toggle(label) {
    setChecked(previous => {
      const next = new Set(previous);
      if (!next.delete(label)) next.add(label);
      return next;
    });
  }
  return (
    <section aria-label="Check before sharing" className="mt-3 rounded-xl border border-amber-300 bg-amber-50 px-3 py-3 text-sm leading-5 text-amber-950">
      <div className="flex flex-wrap items-center justify-between gap-1">
        <strong>Check before sharing</strong>
        {total > 0 && <span role="status" className="text-xs font-semibold tabular-nums">{checked.size} of {total} checked</span>}
      </div>
      {info.support_copies > 0 && <p className="mt-1">Review each separate copy and its matching answer key in the private kit.</p>}
      {total > 0 && <p className="mt-1 text-[13px]">Open a day to review its notes. Checks reset when you refresh or leave this pack.</p>}
      {days.map(({ day, items }) => (
        <details key={day} className="mt-1 rounded-lg border border-amber-200 bg-white">
          <summary className="min-h-11 cursor-pointer rounded-lg px-3 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-teal-800">
            <span className="float-right text-xs font-medium leading-5 tabular-nums">
              {items.filter(item => checked.has(item.label)).length} / {items.length}
            </span>
            {day}
          </summary>
          {items.map(({ label, name, cue }) => (
            <label key={label} className="flex min-h-11 cursor-pointer items-start gap-3 border-t border-amber-100 px-3 py-2 text-[var(--text-dark)]">
              <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-emerald-900"
                checked={checked.has(label)} onChange={() => toggle(label)} />
              <span><span className="sr-only">{day} </span><strong className="inline-block first-letter:uppercase">{name}</strong>
                {cue && <span className="block text-[13px] text-[var(--text-mid)]">{cue}</span>}
              </span>
            </label>
          ))}
        </details>
      ))}
    </section>
  );
}

function Downloads({ planId, classId, disabled, hasQuiz }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [refresh, setRefresh] = useState(0);
  const pending = useRef(null);
  const noteId = useId();

  useEffect(() => {
    const controller = new AbortController();
    setInfo(null);
    setError('');
    apiFetch(packEndpoint(planId, classId), { signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setInfo(result);
    }).catch(problem => {
      if (!controller.signal.aborted) setError(packError(problem));
    });
    return () => {
      controller.abort();
      pending.current?.abort();
    };
  }, [planId, classId, refresh]);

  async function download(audience) {
    if (disabled || !info?.ready || pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    const epoch = sessionEpoch();
    setBusy(audience);
    setError('');
    try {
      const response = await apiRequest(packEndpoint(planId, classId, audience, info.revision),
        { signal: controller.signal });
      if (response.headers.get('content-type') !== 'application/zip') throw new Error('File unavailable.');
      const blob = await response.blob();
      if (controller.signal.aborted || sessionEpoch() !== epoch) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = packName(audience, info.week);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (problem) {
      if (controller.signal.aborted || sessionEpoch() !== epoch) return;
      if ([404, 409].includes(problem?.status)) setInfo(null);
      setError(packError(problem));
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy('');
    }
  }

  const contents = info?.ready ? packContents(info) : null;
  const checking = !info && !error;
  const includesAssessment = hasQuiz || info?.assessment_files > 0;
  const choices = [
    ['practice', 'Practice only · ZIP', 'Quizzes and tests stay out of this ZIP.'],
    ['class', 'Class files · ZIP', includesAssessment
      ? 'Includes the assessment. Share it when students are ready.'
      : 'No answer keys, teacher notes or separate support copies.'],
    ['teacher', 'Private teacher kit · ZIP', 'Keep this ZIP private. Give support copies individually.'],
  ];
  return (
    <div className="mb-4 rounded-2xl border border-[var(--border)] bg-[var(--cream)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-serif text-lg text-[var(--text-dark)]">Download this pack</h3>
        <button type="button" onClick={() => setRefresh(n => n + 1)} disabled={disabled || !!busy || checking}
          className="inline-flex min-h-9 items-center gap-1.5 text-xs font-semibold text-[var(--text-mid)] disabled:opacity-60">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Refresh files
        </button>
      </div>
      <p role="status" className="text-[13px] leading-5 text-[var(--text-mid)]">
        {checking ? 'Checking materials and answer keys…' : info?.message ||
          (busy ? 'Preparing your ZIP. Keep this page open.' : contents && 'Review each file before sharing. No files will be posted.')}
      </p>
      {contents && includesAssessment && (info.teaching_slides > 0 || info.response_slides > 0) && (
        <p className="mt-1 text-[13px] leading-5 text-[var(--text-dark)]">
          For independent assessment, close the slides and share only the quiz and permitted aids. Worked examples may use the same data.
        </p>
      )}
      {contents && <ReviewList key={info.revision + '/' + refresh} info={info} />}
      {error && <p role="alert" className="mt-2 text-sm text-red-800">{error}</p>}
      {contents && (
        <div className="mt-3 grid gap-3" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 14rem), 1fr))' }}>
          {choices.map(([audience, label, note]) => {
            if (audience === 'practice' && !contents.practice) return null;
            if (audience === 'class' && !info.class_files) return null;
            const privateKit = audience === 'teacher';
            const primary = audience === (contents.practice ? 'practice' : 'class');
            const Icon = busy === audience ? Loader2 : privateKit ? LockKeyhole : Download;
            return (
              <div key={audience} className="min-w-0 rounded-2xl border border-[var(--border)] bg-white p-3">
                <button type="button" disabled={disabled || !!busy} onClick={() => download(audience)}
                  aria-describedby={noteId + audience} aria-busy={busy === audience}
                  className={'inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border px-3 py-2 text-sm font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900 disabled:opacity-60 ' +
                    (primary ? 'border-emerald-900 bg-emerald-900 text-white hover:bg-emerald-800' :
                      'border-[var(--border)] bg-white text-[var(--text-dark)] hover:bg-emerald-50')}>
                  <Icon aria-hidden className={'h-4 w-4 shrink-0 ' + (busy === audience ? 'motion-safe:animate-spin' : '')} />
                  {label}
                </button>
                <div id={noteId + audience} className="mt-2 text-[13px] leading-5">
                  <p className="text-[var(--text-mid)]">{contents[audience]}</p>
                  <p className={'mt-1 font-semibold ' + (audience === 'class' && includesAssessment
                    ? 'text-amber-900' : 'text-[var(--text-dark)]')}>{note}</p>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function LessonDownloads({ pack, classId, disabled = false }) {
  if (!pack?.plan_id || !classId || ['suggested', 'discarded'].includes(pack.status)) return null;
  if (pack.status !== 'complete') {
    return <p role="status" className="mb-4 text-sm text-[var(--text-mid)]">
      {pack.status === 'generating' ? 'ZIP downloads will appear when all materials are ready.'
        : 'The ZIP needs every material. Check any unfinished items below.'}
    </p>;
  }
  // Switching classes or replacing a pack cancels the previous request, including an in-flight ZIP.
  const key = [classId, pack.plan_id, ...(pack.assignments || []).map(item => item.assignment_id)].join('/');
  return <Downloads key={key} classId={classId} planId={pack.plan_id} disabled={disabled}
    hasQuiz={pack.assignments?.some(item => item.template === 'quiz_test')} />;
}
