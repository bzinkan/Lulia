'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import OptionCNames from '@/components/gradebook/OptionCNames';
import ScoreFileImport from '@/components/gradebook/ScoreFileImport';
import { lastReaderMethod, recordReaderLaunch } from '@/lib/readerLaunch.mjs';
import { OPTIONC_NONCE, OPTIONC_READY, optioncCsv, optioncMessage } from '@/lib/optioncImport.mjs';
import { optioncNames } from '@/lib/optioncNames.mjs';

// What the 🟧 Lulia bookmark brings from OptionC: a class gradebook's scores to review, or, from an assignment's grades
// page, the names it could not find there, for Lulia to check their spelling (components/gradebook/OptionCNames).
export default function OptionCImportPage() {
  const { teacher } = useAuth();
  return teacher?.teacher_id ? <OptionCReview key={teacher.teacher_id} teacher={teacher} /> : null;
}

function OptionCReview({ teacher }) {
  const { classes, setActiveClassId } = useClassContext();
  const [incoming, setIncoming] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [via, setVia] = useState(null);
  const [report, setReport] = useState(null);
  const [names, setNames] = useState(null);         // { handed, nonce, reply }
  const [classId, setClassId] = useState('');
  const [preview, setPreview] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    const nonce = window.location.hash.slice(1);
    const opener = window.opener;
    setVia(lastReaderMethod(window.localStorage, 'optionc-import'));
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
      setVia(recordReaderLaunch(window.localStorage, job, message || handed)?.via);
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

  const file = useMemo(() => report
    ? new File([optioncCsv(report)], 'OptionC bookmark grades.csv', { type: 'text/csv' }) : null, [report]);
  const destination = classes.find((cls) => cls.class_id === classId);

  if (names) {
    return (
      <div className="mx-auto max-w-xl rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5 sm:p-6">
        <h1 className="font-serif text-[26px]">Names OptionC spells another way</h1>
        <OptionCNames handed={names.handed} nonce={names.nonce} reply={names.reply} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-5 sm:p-6">
      <h1 className="font-serif text-[26px]">Import from OptionC</h1>
      {saved ? (
        <div className="mt-3 space-y-3">
          <p role="status">Scores imported into <strong>{destination?.name}</strong>.</p>
          <Link href="/grades?view=gradebook" className="font-bold text-[var(--coral)] underline">Open gradebook</Link>
        </div>
      ) : report ? (
        <div className="mt-3 space-y-4">
          <p>
            {report.className && <><strong>{report.className}</strong><br /></>}
            {report.columns.length} {report.columns.length === 1 ? 'assignment' : 'assignments'} from OptionC.
          </p>
          {classes.length ? (
            <form className="space-y-3" onSubmit={(event) => {
              event.preventDefault();
              if (destination) setPreview(true);
            }}>
              <label className="block text-sm font-bold">
                Import into this Lulia class
                <select className="mt-1 block w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2"
                  value={classId} onChange={(event) => setClassId(event.target.value)} required>
                  <option value="">Choose a class</option>
                  {classes.map((cls) => <option key={cls.class_id} value={cls.class_id}>{cls.name}</option>)}
                </select>
              </label>
              <button type="submit" disabled={!destination}
                className="action-primary rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-60">Review scores</button>
            </form>
          ) : <p>Add a class in Lulia, then return to OptionC and click {via === 'extension' ? 'the Lulia toolbar icon' : 'your Lulia bookmark'} again.</p>}
        </div>
      ) : incoming ? (
        <p className="mt-3" role="status">Reading your OptionC gradebook…</p>
      ) : (
        <div className="mt-3 space-y-3">
          {attempted && <p role="status">Lulia is still waiting for OptionC. Return to the same OptionC page and try again.</p>}
          <ol className="ml-5 list-decimal space-y-2">
            <li>Open the OptionC gradebook. Choose <strong>All Assignments</strong> and one class, then click <strong>Go</strong>.</li>
            <li>When the scores appear, click <strong>Lulia Reader</strong> in Chrome and choose <strong>Import grades</strong>.</li>
            <li>Choose the matching class in Lulia and click <strong>Review scores</strong>. Check the assignments and names before importing.</li>
          </ol>
          <p>To use a file instead, export that view to Excel. In your <Link href="/grades?view=gradebook"
            className="font-bold text-[var(--coral)] underline">Lulia gradebook</Link>, choose <strong>Import scores from a file</strong>.</p>
          <Link href="/settings#bookmark" className="font-bold text-[var(--coral)] underline">Set up the bookmark for other OptionC views</Link>
        </div>
      )}
      {preview && destination && (
        <ScoreFileImport key={classId} classId={classId} initialFile={file} optioncClass={destination.name}
          onClose={() => setPreview(false)} onSaved={() => {
            setPreview(false);
            setReport(null);
            setSaved(true);
            setActiveClassId(classId);
          }} />
      )}
    </div>
  );
}
