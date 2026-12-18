'use client';

import { useState } from 'react';
import { useClassContext } from '@/components/ClassContext';
import { suggestReaderClass } from '@/lib/scoreFile.mjs';
import ScoreFileImport from './ScoreFileImport';
import SupportFromReport from './ScoreSupportReview';

// The handoff is local. A suggested class never starts a roster lookup. Each preview
// belongs to one explicit choice, including when changing class or leaving support.
export default function ReaderGradeReview({ file, report, optionc = false, onImport, onSaved }) {
  const { classes, loading, setActiveClassId } = useClassContext();
  const [chosen, setChosen] = useState(null);
  const [reviewing, setReviewing] = useState(null);
  const intent = optionc ? 'import_scores' : report.action;
  const support = intent === 'support' || intent === 'reteach';
  const suggested = optionc ? suggestReaderClass(classes, report.className) : '';
  const classId = chosen ?? suggested;
  const destination = classes.find(c => c.class_id === classId);
  const reviewingHere = reviewing && destination && reviewing.class_id === classId && reviewing.name === destination.name;

  if (loading && !reviewingHere) return <p role="status">Loading your classes…</p>;
  if (!classes.length) return <p>Add a class in Lulia, then return to the report and open it again.</p>;

  if (!reviewingHere) return (
    <form className="space-y-3" onSubmit={event => {
      event.preventDefault();
      if (!destination) return;
      setChosen(classId);
      setReviewing(destination);
    }}>
      <label className="block text-sm font-bold">
        {support ? 'Review scores for this class' : 'Import into this Lulia class'}
        <select className="mt-1 block w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2"
          value={destination ? classId : ''} onChange={event => setChosen(event.target.value)} required>
          <option value="">Choose a class</option>
          {classes.map(cls => <option key={cls.class_id} value={cls.class_id}>
            {cls.name}{cls.period ? ' · ' + cls.period : ''}
          </option>)}
        </select>
      </label>
      {reviewing && <p role="alert">This class changed. Check the destination and review again.</p>}
      <p className="text-sm text-[var(--text-mid)]">
        {chosen === null && suggested && <>Lulia suggested this class by name. </>}
        Review sends the names and scores to Lulia to match your class list. No grades will change.
      </p>
      <button type="submit" disabled={!destination}
        className="action-primary rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-60">Review scores</button>
    </form>
  );

  if (support) return (
    <>
      <button type="button" className="text-sm font-bold underline" onClick={() => setReviewing(null)}>Change class</button>
      <SupportFromReport key={classId} intent={intent} classroom={destination} file={file} title={report.title}
        onImport={() => { setReviewing(null); onImport(); }} />
    </>
  );

  return (
    <ScoreFileImport key={classId} classId={classId} initialFile={file}
      optioncClass={optionc ? destination.name : undefined}
      scoreTableTitle={optionc ? undefined : report.title} scoreTableClass={optionc ? undefined : destination.name}
      onClose={() => setReviewing(null)} onSaved={() => {
        setActiveClassId(classId);
        onSaved(destination);
      }} />
  );
}
