'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import SupportFromReport from '@/components/gradebook/ScoreSupportReview';
import ScoreFileImport from '@/components/gradebook/ScoreFileImport';
import { fetchReaderMode } from '@/lib/readerMode';
import { READER_STORE_ID, SCORE_TABLE_CLAIM, SCORE_TABLE_PATH, TRANSFER_ID, reviewCsv,
  validScoreTable } from '@/lib/scoreTableImport.mjs';

export default function ScoreTablePage() {
  const { teacher } = useAuth();
  return teacher?.teacher_id ? <ScoreTableReview key={teacher.teacher_id} teacher={teacher} /> : null;
}

function ScoreTableReview({ teacher }) {
  const { classes, setActiveClassId } = useClassContext();
  const handoff = useRef(null);
  const [report, setReport] = useState(null);
  const [status, setStatus] = useState('waiting');
  const [classId, setClassId] = useState('');
  const [preview, setPreview] = useState(false);
  const support = ['support', 'reteach'].includes(report?.action);
  const destination = classes?.find((cls) => cls.class_id === classId);
  const file = useMemo(() => report
    ? new File([reviewCsv(report)], 'Score table.csv', { type: 'text/csv' }) : null, [report]);

  useEffect(() => {
    if (!teacher?.onboarding_complete) return;
    const id = window.location.hash.slice(1);
    if (!handoff.current) {
      handoff.current = fetchReaderMode().then((mode) => {
        if (mode === 'off') return { status: 'off' };
        if (!TRANSFER_ID.test(id)) return { status: 'ready' };
        const runtime = window.chrome?.runtime;
        if (!runtime?.sendMessage) return { status: 'retry' };
        return new Promise((resolve) => {
          runtime.sendMessage(READER_STORE_ID, { type: SCORE_TABLE_CLAIM, id }, (incoming) => {
            const error = runtime.lastError;
            resolve(!error && validScoreTable(incoming) ? { status: 'received', incoming } : { status: 'retry' });
          });
        });
      }).catch(() => ({ status: 'retry' }));
    }
    let active = true;
    handoff.current.then(({ status: state, incoming }) => {
      if (!active) return;
      if (window.location.hash) window.history.replaceState(window.history.state, '', SCORE_TABLE_PATH);
      setReport(incoming || null);
      setStatus(state);
    });
    return () => { active = false; };
  }, [teacher?.onboarding_complete]);

  return (
    <section className="mx-auto max-w-xl rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5 sm:p-6">
      <h1 className="font-serif text-[26px]">{report?.action === 'support' ? 'Who needs support?' : report?.action === 'reteach' ? 'Reteach a skill' : 'Read a score table'}</h1>
      {status === 'waiting' && <p role="status" className="mt-3">Getting your selected scores…</p>}
      {status === 'off' && <p role="status" className="mt-3">Score table imports are paused. You can still import a file.</p>}
      {status === 'retry' && <p role="status" className="mt-3">
        Open the score report and click Lulia Reader again to send a fresh copy.
      </p>}
      {status === 'ready' && <p className="mt-3">
        Open a class score report, then choose Read a score table from the Lulia Reader icon in Chrome.
      </p>}
      {status === 'saved' && <p role="status" className="mt-3">Scores imported into <strong>{destination?.name}</strong>.</p>}
      {report && (
        <div className="mt-3 space-y-3">
          <p><strong>{report.title}</strong> · {report.rows.length} {report.rows.length === 1 ? 'row' : 'rows'} selected</p>
          {report.partial && <p role="status">The source showed part of the report. Import the full file if you need the rest.</p>}
          {report.skipped > 0 && <p role="status">{report.skipped} rows skipped because the name was blank or unreadable.</p>}
          {classes?.length ? (
            <form className="space-y-3" onSubmit={(event) => {
              event.preventDefault();
              if (destination) setPreview(true);
            }}>
              <label className="block text-sm font-bold">
                {support ? 'Review scores for this class' : 'Import into this Lulia class'}
                <select className="mt-1 block w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2"
                  value={classId} onChange={(event) => { setClassId(event.target.value); setPreview(false); }} required>
                  <option value="">Choose a class</option>
                  {classes.map((cls) => <option key={cls.class_id} value={cls.class_id}>{cls.name}</option>)}
                </select>
              </label>
              <button type="submit" disabled={!destination}
                className="action-primary rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-60">Review scores</button>
            </form>
          ) : <p>Add a class in Lulia, then return to your report and click the Reader again.</p>}
        </div>
      )}
      <Link href="/grades?view=gradebook" className="mt-4 inline-block font-bold text-[var(--coral)] underline">
        {status === 'saved' ? 'Open gradebook' : 'Open gradebook to import a file'}
      </Link>
      {preview && destination && file && support && (
        <SupportFromReport key={classId} intent={report.action} classroom={destination} file={file} title={report.title}
          onImport={() => { setPreview(false); setReport({ ...report, action: 'import_scores' }); }} />
      )}
      {preview && destination && file && !support && (
        <ScoreFileImport key={classId} classId={classId} initialFile={file} scoreTableTitle={report.title}
          scoreTableClass={destination.name} onClose={() => setPreview(false)} onSaved={() => {
            setPreview(false);
            setReport(null);
            handoff.current = null;
            setStatus('saved');
            setActiveClassId(classId);
          }} />
      )}
    </section>
  );
}
