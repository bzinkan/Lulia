'use client';

import { useEffect, useRef, useState } from 'react';
import { Download, Loader2, LockKeyhole, RefreshCw } from 'lucide-react';
import { apiFetch, apiRequest, sessionEpoch } from '@/lib/api';
import { packContents, packEndpoint, packError, packName } from '@/lib/lessonDownloads.mjs';

function Downloads({ planId, classId, disabled }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [refresh, setRefresh] = useState(0);
  const pending = useRef(null);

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
      {contents && (info.support_copies > 0 || info.review_materials?.length > 0) && (
        <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm leading-6 text-amber-950">
          <strong>Check before sharing</strong>
          {info.support_copies > 0 && <p>Review each separate copy and its matching answer key in the private kit.</p>}
          {info.review_materials?.length > 0 && <ul className="list-disc pl-5">
            {info.review_materials.map(label => (
              <li key={label}>
                {label}
                {info.review_cues?.[label] && <strong className="block text-[13px] leading-5">{info.review_cues[label]}</strong>}
              </li>
            ))}
          </ul>}
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-red-800">{error}</p>}
      {contents && (
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          {['class', 'teacher'].map(audience => {
            const privateKit = audience === 'teacher';
            if (!privateKit && !info.class_files) return null;
            const Icon = busy === audience ? Loader2 : privateKit ? LockKeyhole : Download;
            return (
              <div key={audience}>
                <button type="button" disabled={disabled || !!busy} onClick={() => download(audience)}
                  className={'inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border px-3 py-2 text-sm font-bold disabled:opacity-60 ' +
                    (privateKit ? 'border-[var(--border)] bg-white text-[var(--text-dark)]' : 'border-emerald-900 bg-emerald-900 text-white')}>
                  <Icon aria-hidden className={'h-4 w-4 shrink-0 ' + (busy === audience ? 'animate-spin' : '')} />
                  {privateKit ? 'Private teacher kit · ZIP' : 'Class files · ZIP'}
                </button>
                <p className="mt-2 text-xs leading-5 text-[var(--text-mid)]">{contents[audience]}</p>
                <p className="text-xs font-semibold leading-5 text-[var(--text-dark)]">
                  {privateKit ? 'Keep this ZIP private. Give support copies individually.' : 'No answer keys, teacher notes or separate support copies.'}
                </p>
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
  return <Downloads key={key} classId={classId} planId={pack.plan_id} disabled={disabled} />;
}
