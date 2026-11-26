'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { apiFetch as authenticatedFetch } from '@/lib/api';
import { MAX_EXPORT_BYTES, parseReportExport, validReportPeriod } from './reportImport.mjs';
import { instructionalSkills, learnersInClass, MAX_PRACTICE_TITLE, practiceForLearner, reviewedPractice, trackableItem } from './studentPractice.mjs';
import PracticeFollowup from './PracticeFollowup';

const input = 'mt-1 block w-full rounded-lg border border-[var(--border)] bg-white px-2 py-1.5';
const button = 'rounded-lg bg-[#a84934] px-3 py-2 font-semibold text-white disabled:opacity-50';
const sourceName = provider => provider === 'ixl' ? 'IXL' : 'Quill';
const rosterLabel = student => [student.display_name, 'Class #' + student.class_number].filter(Boolean).join(' · ');

export default function StudentPracticeReview({provider, classId, onReview, plans = [], initialPlan, onCheck, apiFetch = authenticatedFetch}) {
  if (!classId || !onReview || !['ixl','quill'].includes(provider)) return null;
  return <StudentReview key={classId + ':' + provider} {...{provider, classId, onReview, plans, initialPlan, onCheck, apiFetch}} />;
}

function StudentReview({provider, classId, onReview, plans, initialPlan, onCheck, apiFetch}) {
  const [roster, setRoster] = useState(null);
  const [failed, setFailed] = useState(false);
  const [reload, setReload] = useState(0);
  const [studentId, setStudentId] = useState(initialPlan?.student_id || '');
  const [kind, setKind] = useState(initialPlan ? 'export' : 'diagnostic');
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    setRoster(null);
    apiFetch('/api/v1/classes/' + encodeURIComponent(classId) + '/students', {signal:controller.signal})
      .then(data => {
        if (controller.signal.aborted) return;
        if (!Array.isArray(data.students) || (data.class_id && data.class_id !== classId)) throw new Error();
        setRoster(data.students);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [apiFetch, classId, reload]);

  const student = roster?.find(row => row.student_id === studentId);
  const privateNames = useMemo(() => (roster || []).map(row => row.display_name).filter(Boolean), [roster]);
  return <section aria-label="Individual practice review" className="space-y-3 rounded-xl border border-[var(--border)] p-3 text-sm">
    <h3 className="font-semibold">{sourceName(provider)} practice for one student</h3>
    {failed ? <div role="alert">Couldn’t load this class roster. <button type="button" className="underline" onClick={() => setReload(n => n + 1)}>Try again</button></div>
      : roster === null ? <p role="status">Loading the class roster…</p>
      : roster.length === 0 ? <p>Add the student to this class in Lulia to review individual practice.</p>
      : <label className="block">Lulia student
        <select className={input} value={studentId} onChange={e => setStudentId(e.target.value)}>
          <option value="">Choose a student from this class</option>
          {roster.map(row => <option key={row.student_id} value={row.student_id}>{rosterLabel(row)}</option>)}
        </select>
      </label>}
    {student && <>
      <label className="block">Practice evidence
        <select className={input} value={kind} onChange={e => setKind(e.target.value)}>
          <option value="diagnostic">{provider === 'ixl' ? 'IXL Diagnostic Action Plan' : 'Quill Diagnostic Practice Recommendations'}</option>
          <option value="export">{provider === 'ixl' ? 'IXL Score Grid CSV' : 'Quill Premium Data Export CSV'}</option>
        </select>
      </label>
      {kind === 'diagnostic' ? <PracticeProposal key={studentId + ':diagnostic'} {...{provider, student, onReview, kind, privateNames}} />
        : <ExportEvidence key={studentId + ':export'} {...{provider, student, onReview, privateNames, onCheck, initialPlan}}
            plans={plans.filter(p => p.student_id === studentId && p.provider === provider)} />}
    </>}
  </section>;
}

function ExportEvidence({provider, student, onReview, privateNames, plans, onCheck, initialPlan}) {
  const [report, setReport] = useState(null);
  const [classLabel, setClassLabel] = useState('');
  const [learner, setLearner] = useState('');
  const [item, setItem] = useState('');
  const [target, setTarget] = useState('80');
  const [error, setError] = useState('');
  const [filtered, setFiltered] = useState(false);
  const [dates,setDates] = useState({date_from:'',date_to:''});
  const request = useRef(0);
  const classChosen = report && (!report.classes.length || report.classes.includes(classLabel));
  const people = useMemo(() => classChosen ? learnersInClass(report, classLabel) : [], [classChosen, report, classLabel]);
  const person = people.find(row => row.key === learner);
  const validTarget = target.trim() !== '' && Number.isFinite(Number(target)) && Number(target) >= 0 && Number(target) <= 100;
  const ranked = useMemo(() => practiceForLearner(person, report?.dated, Number(target), filtered,report?.filters), [report, person, target, filtered]);
  const restrictedNames = useMemo(() => [...new Set([...privateNames,...(report?.records || [])
    .flatMap(row => [row.sourceName,row.student])])],[privateNames,report]);
  const selected = ranked.items.find(row => row.item === item) || ranked.recommended;
  const period = selected?.date ? {date_from:selected.date,date_to:selected.date} : dates;
  const eligible = selected && trackableItem(selected.item,restrictedNames);
  const invalidPeriod = (period.date_from || period.date_to) && !validReportPeriod(period.date_from,period.date_to);
  const baseline = eligible && (period.date_from || period.date_to) ?
    {item:selected.item,score:selected.score,target:Number(target),...period} : null;

  async function readFile(event) {
    const file = event.target.files?.[0];
    const serial = ++request.current;
    setReport(null); setClassLabel(''); setLearner(''); setItem(''); setError(''); setFiltered(false);
    setDates({date_from:'',date_to:''});
    if (!file) return;
    try {
      if (file.size > MAX_EXPORT_BYTES) throw new Error('Choose a CSV smaller than 5 MB.');
      const parsed = parseReportExport(provider, await file.text());
      if (serial !== request.current) return;
      setReport(parsed);
      if (parsed.classes.length === 1) setClassLabel(parsed.classes[0]);
    } catch (cause) {
      if (serial === request.current) setError(cause.message);
    }
  }

  return <div className="space-y-3">
    <label className="block">Choose a local {sourceName(provider)} CSV
      <input type="file" accept=".csv,text/csv" className={input} onChange={readFile} />
    </label>
    {error && <p role="alert">{error}</p>}
    {report?.classes.length > 0 && <label className="block">Class in the export
      <select className={input} value={classLabel} onChange={e => { setClassLabel(e.target.value); setLearner(''); setItem(''); setFiltered(false); }}>
        <option value="">Choose a report class</option>
        {report.classes.map(label => <option key={label}>{label}</option>)}
      </select>
    </label>}
    {classChosen && <>
      {!report.classes.length && <p>Check that this file belongs to the selected Lulia class. It has no class column.</p>}
      {(report.omitted > 0 || report.omittedColumns > 0) && <p>{report.omitted} incomplete entries and {report.omittedColumns} unrecognized columns were excluded.</p>}
      {people.some(row => row.canConfirmSingleLearner) && <label className="flex items-start gap-2">
        <input type="checkbox" checked={filtered} onChange={e => { setFiltered(e.target.checked); setLearner(''); setItem(''); }} />
        I filtered Quill’s Data Export to this one student before downloading the file.
      </label>}
      <label className="block">Learner in the export
        <select className={input} value={learner} onChange={e => { setLearner(e.target.value); setItem(''); }}>
          <option value="">Match the report learner to {rosterLabel(student)}</option>
          {people.map(row => {
            const unresolved = row.ambiguous && !(row.canConfirmSingleLearner && filtered);
            return <option key={row.key} value={row.key} disabled={unresolved}>{row.label}{unresolved ? ' · ambiguous identity' : ''}</option>;
          })}
        </select>
      </label>
      {people.some(row => row.ambiguous && !row.canConfirmSingleLearner) &&
        <p>Some entries could belong to different students. {provider === 'quill' ? 'Filter Quill’s export to one student or review that student’s diagnostic.' : 'For those learners, review the student’s diagnostic directly.'}</p>}
    </>}
    {person && (!person.ambiguous || (person.canConfirmSingleLearner && filtered)) && <>
      <label className="block">{provider === 'ixl' ? 'SmartScore target' : 'Target percent correct'}
        <input className={input} type="number" min="0" max="100" value={target} onChange={e => setTarget(e.target.value)} />
      </label>
      <p>{report.dated ? 'For each item, Lulia uses the latest scored day in this file.' : 'The scores reflect the report period chosen at export. This file has no row dates.'}</p>
      {!report.dated && <fieldset className="space-y-2">
        <legend className="font-semibold">Export dates</legend>
        <p>Enter the period you selected in {sourceName(provider)} to compare goals across exports.</p>
        <div className="grid grid-cols-2 gap-2">{[['date_from','Period start'],['date_to','Period end']].map(([key,label]) =>
          <label key={key}>{label}<input type="date" className={input} value={dates[key]}
            onChange={e => setDates({...dates,[key]:e.target.value})}/></label>)}</div>
      </fieldset>}
      {onCheck && plans.length > 0 && <PracticeFollowup key={classLabel + ':' + learner}
        plans={plans} items={ranked.items} dates={dates} onCheck={onCheck} initialId={initialPlan?.id}/>}
      {(ranked.ambiguous > 0 || ranked.unscored > 0 || ranked.invalidDate > 0) && <p>
        Excluded {ranked.ambiguous} items with conflicting scores, {ranked.unscored} items without scores and {ranked.invalidDate} undated entries.
      </p>}
      {validTarget && <>
        <p>{ranked.recommended ? 'Start with ' + ranked.recommended.item + '. Its score of ' + ranked.recommended.score +
          (provider === 'quill' ? '%' : '') + ' is the lowest recorded score below your target.'
          : ranked.items.length ? 'Every scored item meets this target. Choose an item if you want follow-up practice.'
          : 'There is no usable score for this learner in this export. You can review their provider diagnostic instead.'}</p>
        {ranked.items.length > 0 && <label className="block">Item to follow up
          <select className={input} value={selected?.item || ''} onChange={e => setItem(e.target.value)}>
            <option value="">Choose an item</option>
            {ranked.items.map(row => <option key={row.item} value={row.item}>
              {row.item} · {row.score}{provider === 'quill' ? '%' : ''}{row.date && ' · ' + row.date}
            </option>)}
          </select>
        </label>}
        {selected && !eligible && <p>Only the public practice you choose below can be saved. This item’s title is unsuitable for score tracking.</p>}
        {invalidPeriod && <p role="status">Enter both export dates in chronological order, or clear both fields to save only the practice plan.</p>}
        {selected && !invalidPeriod && <PracticeProposal key={JSON.stringify([classLabel, learner, selected.item,baseline])}
          {...{provider, student, onReview,baseline}} kind="export" initialSkill={selected.skill} sourceLearner={person.label}
          privateNames={restrictedNames} />}
      </>}
    </>}
  </div>;
}

function PracticeProposal({provider, student, onReview, kind, privateNames, baseline, initialSkill = '', sourceLearner}) {
  const [choice, setChoice] = useState(initialSkill || (kind === 'export' ? 'custom' : ''));
  const [custom, setCustom] = useState('');
  const [reference, setReference] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [checked, setChecked] = useState(false);
  const submitting = useRef(false);
  const skill = choice === 'custom' ? custom : choice;
  const payload = reviewedPractice({provider, student_id:student.student_id, skill, practice_ref:reference, evidence_kind:kind,baseline},privateNames);
  function edit(setter, value) {
    setter(value); setChecked(false); setNotice('');
  }
  async function submit() {
    if (!payload || !checked || submitting.current) return;
    submitting.current = true;
    setBusy(true); setNotice('');
    try {
      const accepted = await onReview(payload);
      if (accepted === false) throw new Error();
      setNotice('Practice reviewed in Lulia.');
      setChecked(false);
    } catch {
      setNotice('Couldn’t save this review. Check the public practice reference and try again.');
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  return <fieldset disabled={busy} className="space-y-3">
    {kind === 'diagnostic' ? <p>Open the diagnostic for {rosterLabel(student)} and choose the practice it recommends.</p>
      : provider === 'quill' && <p>A Quill activity score describes completed work. Check this student’s diagnostic or activity library to choose the follow-up pack.</p>}
    <label className="block">Instructional skill
      <select className={input} value={choice} onChange={e => edit(setChoice, e.target.value)}>
        <option value="">Match the practice to a skill</option>
        {instructionalSkills.map(label => <option key={label}>{label}</option>)}
        <option value="custom">Enter a different instructional skill</option>
      </select>
    </label>
    {choice === 'custom' && <label className="block">Public instructional goal
      <input className={input} maxLength={MAX_PRACTICE_TITLE} value={custom} onChange={e => edit(setCustom, e.target.value)}
        placeholder="e.g. Solving quadratic equations by factoring" />
    </label>}
    <label className="block">{provider === 'ixl' ? 'IXL permanent skill ID' : 'Exact Quill practice pack or activity title'}
      <input className={input} value={reference} onChange={e => edit(setReference, e.target.value)}
        maxLength={provider === 'ixl' ? 3 : MAX_PRACTICE_TITLE} placeholder={provider === 'ixl' ? 'Three characters, e.g. M2C' : 'Public instructional title'} />
    </label>
    {skill && reference && !payload && <p role="status">Check that the skill and practice reference contain only instructional information. {provider === 'ixl' ? 'Use the three-character permanent skill ID.' : 'Use the public Quill title.'}</p>}
    {payload && <>
      <p>{rosterLabel(student)} · {skill} · {sourceName(provider)} · {payload.practice_ref}</p>
      {payload.baseline && <p>Save {baseline.item} at {baseline.score} with target {baseline.target} for comparison with a later export.</p>}
      <label className="flex items-start gap-2">
        <input type="checkbox" checked={checked} onChange={e => setChecked(e.target.checked)} />
        {sourceLearner ? 'I matched ' + sourceLearner + ' to this Lulia student and checked the practice in ' + sourceName(provider) + '.'
          : 'I checked this student and practice in ' + sourceName(provider) + '’s diagnostic.'}
      </label>
    </>}
    <button type="button" disabled={!payload || !checked || busy} className={button} onClick={submit}>Save reviewed practice in Lulia</button>
    {notice && <p role="status">{notice}</p>}
  </fieldset>;
}
