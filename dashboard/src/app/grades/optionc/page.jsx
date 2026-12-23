'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useAuth } from '@/components/AuthContext';
import OptionCNames from '@/components/gradebook/OptionCNames';
import ReaderGradeReview from '@/components/gradebook/ReaderGradeReview';
import { ReaderHelp } from '@/components/bookmarks/ReaderSetup';
import { recordReaderLaunch } from '@/lib/readerLaunch.mjs';
import { OPTIONC_NONCE, OPTIONC_READY, optioncCsv, optioncMessage } from '@/lib/optioncImport.mjs';
import { optioncNames } from '@/lib/optioncNames.mjs';

// What Lulia receives from OptionC: a class gradebook's scores to review, or, from an assignment's grades
// page, the names it could not find there, for Lulia to check their spelling (components/gradebook/OptionCNames).
export default function OptionCImportPage() {
  const { teacher } = useAuth();
  return teacher?.teacher_id ? <OptionCReview key={teacher.teacher_id} teacher={teacher} /> : null;
}

function OptionCReview({ teacher }) {
  const [incoming, setIncoming] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [report, setReport] = useState(null);
  const [names, setNames] = useState(null);         // { handed, nonce, reply }
  const [saved, setSaved] = useState(null);

  useEffect(() => {
    const nonce = window.location.hash.slice(1);
    const opener = window.opener;
    if (!teacher?.onboarding_complete || !OPTIONC_NONCE.test(nonce)) return;
    setAttempted(true);
    if (!opener) return;
    setIncoming(true);
    const timer = window.setTimeout(() => setIncoming(false), 10000);
    const expires = Date.now() + 60_000;
    function receive(event) {
      if (event.data?.via === 'extension' && Date.now() >= expires) return;
      const message = optioncMessage(event, opener, nonce);
      const handed = message ? null : optioncNames(event, opener, nonce);
      if (!message && !handed) return;
      window.clearTimeout(timer);
      window.removeEventListener('message', receive);
      window.history.replaceState(window.history.state, '', window.location.pathname);
      const job = message ? 'optionc-import' : 'optionc-fill';
      recordReaderLaunch(window.localStorage, job, message || handed);
      if (message) setReport(message.report);
      // The answer goes back only to the OptionC page that sent the names, at the origin it sent them from.
      else setNames({ handed, nonce, reply: (answer) => opener.postMessage(answer, event.origin) });
      setIncoming(false);
    }
    window.addEventListener('message', receive);
    // This contains only a nonce. The OptionC tab checks the exact Lulia origin and window before replying.
    opener.postMessage({ type: OPTIONC_READY, nonce }, '*');
    const expiry = window.setTimeout(() => window.removeEventListener('message', receive), 120_000);
    return () => {
      window.clearTimeout(expiry);
      window.clearTimeout(timer);
      window.removeEventListener('message', receive);
    };
  }, [teacher?.onboarding_complete]);

  // The score-file parser uses this filename to recognize the OptionC format for both launch methods.
  const file = useMemo(() => report
    ? new File([optioncCsv(report)], 'OptionC bookmark grades.csv', { type: 'text/csv' }) : null, [report]);

  if (names) {
    return (
      <div className="mx-auto max-w-xl rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5 sm:p-6">
        <h1 className="font-serif text-[26px]">Names OptionC spells another way</h1>
        <OptionCNames handed={names.handed} nonce={names.nonce} reply={names.reply} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5 sm:p-6">
      <h1 className="font-serif text-[26px]">Import from OptionC</h1>
      {saved ? (
        <div className="mt-3 space-y-3">
          <p role="status">Scores imported into <strong>{saved.name}</strong>.</p>
          <Link href="/grades?view=gradebook" className="font-bold text-[var(--coral)] underline">Open gradebook</Link>
        </div>
      ) : report ? (
        <div className="mt-3 space-y-4">
          <p>
            {report.className && <><strong>{report.className}</strong> · </>}
            {report.columns.length} {report.columns.length === 1 ? 'assignment' : 'assignments'} · {report.rows.length} {report.rows.length === 1 ? 'student' : 'students'}
          </p>
          <ReaderGradeReview optionc report={report} file={file} onSaved={destination => {
            setSaved(destination);
            setReport(null);
          }} />
        </div>
      ) : incoming ? (
        <p className="mt-3" role="status">Reading your OptionC gradebook…</p>
      ) : (
        <div className="mt-3 space-y-3">
          {attempted && <p role="status">Lulia is still waiting for OptionC. Return to the same OptionC page and try again.</p>}
          <ol className="ml-5 list-decimal space-y-2">
            <li>Open the OptionC gradebook. Choose <strong>All Assignments</strong> and one class, then click <strong>Go</strong>.</li>
            <li>When the scores appear, click <strong>Lulia Reader</strong> in Chrome and choose <strong>Review in Lulia</strong>.</li>
            <li>Check the class in Lulia and click <strong>Review scores</strong>. Check the assignments and names before importing.</li>
          </ol>
          <p>To use a file instead, export that view to Excel. In your <Link href="/grades?view=gradebook"
            className="font-bold text-[var(--coral)] underline">Lulia gradebook</Link>, choose <strong>Import scores</strong>.</p>
          <ReaderHelp>
            <p>If the student list scrolls separately from the assignments, use the Excel export above.
              For a single class table, click the Lulia bookmark once the scores appear.</p>
          </ReaderHelp>
        </div>
      )}
    </div>
  );
}
