'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useAuth } from '@/components/AuthContext';
import ReaderGradeReview from '@/components/gradebook/ReaderGradeReview';
import { fetchReaderMode } from '@/lib/readerMode';
import { READER_STORE_ID, SCORE_TABLE_CLAIM, SCORE_TABLE_PATH, TRANSFER_ID, reviewCsv,
  validScoreTable } from '@/lib/scoreTableImport.mjs';

export default function ScoreTablePage() {
  const { teacher } = useAuth();
  return teacher?.teacher_id ? <ScoreTableReview key={teacher.teacher_id} teacher={teacher} /> : null;
}

function ScoreTableReview({ teacher }) {
  const handoff = useRef(null);
  const [report, setReport] = useState(null);
  const [status, setStatus] = useState('waiting');
  const [saved, setSaved] = useState(null);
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
    <section className="mx-auto max-w-3xl rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5 sm:p-6">
      <h1 className="font-serif text-[26px]">{report?.action === 'support' ? 'Who needs support?' : report?.action === 'reteach' ? 'Reteach a skill' : 'Import scores'}</h1>
      {status === 'waiting' && <p role="status" className="mt-3">Getting your selected scores…</p>}
      {status === 'off' && <p role="status" className="mt-3">Reader imports are paused. You can still import a file.</p>}
      {status === 'retry' && <p role="status" className="mt-3">
        Open the score report and click Lulia Reader again to send a fresh copy.
      </p>}
      {status === 'ready' && <p className="mt-3">
        Open the class report, then click Lulia Reader in Chrome to review your scores.
      </p>}
      {status === 'saved' && <p role="status" className="mt-3">Scores imported into <strong>{saved?.name}</strong>.</p>}
      {report && (
        <div className="mt-3 space-y-3">
          <p><strong>{report.title}</strong> · {report.rows.length} {report.rows.length === 1 ? 'student' : 'students'}</p>
          {report.partial && <p role="status">The source showed part of the report. Import the full file if you need the rest.</p>}
          {report.skipped > 0 && <p role="status">{report.skipped} skipped because the name was blank or unreadable.</p>}
          <ReaderGradeReview report={report} file={file}
            onImport={() => setReport({ ...report, action: 'import_scores' })}
            onSaved={destination => {
              setSaved(destination);
              setReport(null);
              handoff.current = null;
              setStatus('saved');
            }} />
        </div>
      )}
      <Link href="/grades?view=gradebook" className="mt-4 inline-block font-bold text-[var(--coral)] underline">
        {status === 'saved' ? 'Open gradebook' : 'Open gradebook to import a file'}
      </Link>
    </section>
  );
}
