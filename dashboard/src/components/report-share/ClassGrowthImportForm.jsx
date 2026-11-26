'use client';

import {useEffect, useMemo, useRef, useState} from 'react';
import {apiFetch} from '@/lib/api';
import {Primary, Quiet} from '@/components/lulia/ItemCard';
import {MAX_EXPORT_BYTES, validReportPeriod} from './reportImport.mjs';
import {buildClassGrowthReview, growthGoal, parseIxl, parseMap} from './classGrowthImport.mjs';
import ClassGrowthReport from './ClassGrowthReport';
import ClassListEditor from '@/components/classes/ClassListEditor';
import {classGoalScores, laterWindow, periodLabel} from './growthFollowup.mjs';

const field = 'mt-1 block w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm';
const guides = {
  ixl:'https://www.ixl.com/help-center/article/2441328/how_do_i_export_my_students__scores',
  map:'https://teach.mapnwea.org/assist/help_map/Content/Data/DataExportHowto.htm',
};

function ScopeField({label, options, value, onChange, maxLength}) {
  return <label className="block">{label}
    {options.length ? <select className={field} value={value} onChange={e => onChange(e.target.value)}>
      <option value="">Choose {label.toLowerCase()}</option>
      {options.map(v => <option key={v} value={v}>{v}</option>)}
    </select> : <input className={field} value={value} onChange={e => onChange(e.target.value)} maxLength={maxLength}/>}
  </label>;
}

function matchLabel(match) {
  const showId = match.sourceId && match.label !== match.sourceId && !match.label.endsWith(' · ' + match.sourceId);
  return (match.source === 'ixl' ? 'IXL' : 'MAP') + ' · ' + match.label + (showId ? ' · Report ID ' + match.sourceId : '');
}

function RosterMatches({matches, roster, overrides, onChange, conflicts}) {
  const [all,setAll] = useState(false);
  const [query,setQuery] = useState('');
  const [limit,setLimit] = useState(20);
  const unresolved = matches.filter(m => !m.student_id && !m.skipped);
  const skipped = matches.filter(m => m.skipped).length;
  const candidates = all ? matches : unresolved;
  const filter = query.trim().toLowerCase();
  const showing = filter ? candidates.filter(m => matchLabel(m).toLowerCase().includes(filter)) : candidates;
  return <section aria-label="Roster matches" className="space-y-2 rounded-xl border border-[var(--border)] p-4">
    <h3 className="font-semibold">Match report learners</h3>
    <p>{matches.filter(m => m.student_id).length} source entries matched. {unresolved.length} need review. {skipped} skipped.</p>
    {unresolved.length > 0 && <p>Choose a roster student for any unmatched entry you recognize. Entries left unmatched stay out of the plan.</p>}
    {conflicts > 0 && <p role="alert">More than one learner from the same file is linked to one roster student. Change or skip the extra match.</p>}
    <button type="button" className="font-semibold underline" aria-expanded={all} onClick={() => {setAll(!all);setLimit(20);setQuery('');}}>
      {all ? 'Show unresolved matches' : 'Review all matches'}
    </button>
    {(candidates.length > 20 || query) && <label className="block">Find a learner in the files
      <input type="search" className={field} value={query} onChange={e => {setQuery(e.target.value);setLimit(20);}}/>
    </label>}
    <div className="grid gap-3 sm:grid-cols-2">{showing.slice(0,limit).map(m => <label className="block" key={m.key}>
      {matchLabel(m)}
      {m.reason && <span className="block text-xs text-[var(--text-mid)]">{m.reason}</span>}
      <select className={field} aria-label={'Match ' + matchLabel(m)} value={overrides[m.key] ?? m.student_id ?? ''}
        onChange={e => onChange(m.key,e.target.value)}>
        <option value="">Unmatched</option>
        <option value="skip">Skip this entry</option>
        {!m.blocked && roster.map(s => <option value={s.student_id} key={s.student_id}>{s.display_name || 'Student'} · Class #{s.class_number}</option>)}
      </select>
    </label>)}</div>
    {showing.length > limit && <Quiet onClick={() => setLimit(n => n + 20)}>Show more matches</Quiet>}
    {filter && !showing.length && <p>No matching report entries.</p>}
  </section>;
}

function initialValue(options, fallback) {
  if (options.length === 1) return options[0];
  if (options.length) return options.includes(fallback) ? fallback : '';
  return String(fallback ?? '');
}

export default function ClassGrowthImportForm({classId, className, defaultGrade, defaultSubject, reports, onSave}) {
  const [roster,setRoster] = useState(null);
  const [rosterError,setRosterError] = useState(false);
  const [editingRoster,setEditingRoster] = useState(false);
  const [rosterAttempt,setRosterAttempt] = useState(0);
  const [ixl,setIxl] = useState(null);
  const [map,setMap] = useState(null);
  const [fileIssue,setFileIssue] = useState({});
  const [reading,setReading] = useState({});
  const [scope,setScope] = useState({classLabel:'',grade:String(defaultGrade ?? ''),subject:defaultSubject || '',
    dateFrom:'',dateTo:'',target:'80',mapAssessment:''});
  const [mapTerm,setMapTerm] = useState('');
  const [overrides,setOverrides] = useState({});
  const [startingSkills,setStartingSkills] = useState({});
  const [goals,setGoals] = useState({});
  const [reviewing,setReviewing] = useState(false);
  const [priorChoice,setPriorChoice] = useState(null);
  const [loadedPrior,setLoadedPrior] = useState(null);
  const [priorAttempt,setPriorAttempt] = useState(0);
  const [saving,setSaving] = useState(false);
  const [notice,setNotice] = useState('');
  const [mapInputKey,setMapInputKey] = useState(0);
  const files = useRef({ixl:0,map:0});
  const operation = useRef(null);
  const inFlight = useRef(false);
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => { live.current = false; };
  },[]);
  useEffect(() => {
    const controller = new AbortController();
    setRoster(null);
    setRosterError(false);
    apiFetch('/api/v1/classes/' + encodeURIComponent(classId) + '/students',{signal:controller.signal})
      .then(res => {
        if (controller.signal.aborted) return;
        if (!Array.isArray(res.students) || (res.class_id && res.class_id !== classId)) throw new Error();
        setRoster(res.students);
      })
      .catch(() => { if (!controller.signal.aborted) setRosterError(true); });
    return () => controller.abort();
  },[classId,rosterAttempt]);

  const assessment = map?.assessments.find(a => a.key === scope.mapAssessment);
  const term = (assessment?.term || mapTerm).trim();
  const checkedScope = useMemo(() => ({...scope,grade:scope.grade.trim(),subject:scope.subject.trim(),
    target:scope.target.trim() ? Number(scope.target) : NaN}),[scope]);
  const result = useMemo(() => {
    if (!reviewing || !ixl || !roster) return {};
    try { return {review:buildClassGrowthReview({ixl,map,roster,scope:checkedScope,overrides})}; }
    catch (error) { return {error:error.message}; }
  },[reviewing,ixl,map,roster,checkedScope,overrides]);
  const earlier = (reports || []).filter(r => reviewing && r.grade.toLowerCase() === checkedScope.grade.toLowerCase() &&
    r.subject.toLowerCase() === checkedScope.subject.toLowerCase() && laterWindow(r,{date_from:scope.dateFrom,date_to:scope.dateTo}))
    .sort((a,b) => b.date_to.localeCompare(a.date_to));
  const priorId = priorChoice === '' ? '' : (earlier.find(r => r.id === priorChoice) || earlier[0])?.id;
  useEffect(() => {
    if (!priorId) return;
    const controller = new AbortController();
    setLoadedPrior(null);
    apiFetch('/api/v1/lulia/practice/' + encodeURIComponent(classId) + '/growth-reports/' + encodeURIComponent(priorId),
      {signal:controller.signal}).then(report => {
      if (!controller.signal.aborted) setLoadedPrior({id:priorId,report});
    }).catch(() => {if (!controller.signal.aborted) setLoadedPrior({id:priorId,error:true});});
    return () => controller.abort();
  },[classId,priorId,priorAttempt]);
  const prior = priorId && loadedPrior?.id === priorId ? loadedPrior.report : null;
  const waitingForPrior = !!priorId && !prior;

  function resetReview() {
    setReviewing(false);
    setPriorChoice(null);
    setOverrides({});
    setStartingSkills({});
    setGoals({});
    setNotice('');
  }
  function changeScope(key,value) {
    setScope(old => ({...old,[key]:value}));
    resetReview();
  }
  async function readFile(source,file) {
    const id = ++files.current[source];
    resetReview();
    setReading(old => ({...old,[source]:!!file}));
    setFileIssue(old => ({...old,[source]:''}));
    if (source === 'ixl') setIxl(null);
    else { setMap(null); setMapTerm(''); setScope(old => ({...old,mapAssessment:''})); }
    if (!file) return;
    try {
      if (file.size > MAX_EXPORT_BYTES) throw new Error('Choose a CSV smaller than 5 MB.');
      if (!/\.csv$/i.test(file.name)) throw new Error('Save this worksheet as a CSV file and choose it again.');
      const parsed = (source === 'ixl' ? parseIxl : parseMap)(await file.text());
      if (!live.current || files.current[source] !== id) return;
      if (source === 'ixl') {
        let first = '', last = '';
        if (parsed.dated) for (const row of parsed.records) {
          if (!row.date) continue;
          if (!first || row.date < first) first = row.date;
          if (!last || row.date > last) last = row.date;
        }
        setScope(old => ({...old,classLabel:initialValue(parsed.classes,''),
          grade:initialValue(parsed.grades,String(defaultGrade ?? '')),subject:initialValue(parsed.subjects,defaultSubject),
          dateFrom:first,dateTo:last}));
        setIxl(parsed);
      } else {
        setScope(old => ({...old,mapAssessment:parsed.assessments.length === 1 ? parsed.assessments[0].key : ''}));
        setMap(parsed);
      }
    } catch (error) {
      if (live.current && files.current[source] === id) setFileIssue(old => ({...old,[source]:error.message}));
    } finally {
      if (live.current && files.current[source] === id) setReading(old => ({...old,[source]:false}));
    }
  }

  const ready = !!ixl && !!roster?.length && !reading.ixl && !reading.map && !fileIssue.map && !fileIssue.ixl &&
    (!ixl.classes.length || !!scope.classLabel) && !!checkedScope.grade && !!checkedScope.subject &&
    validReportPeriod(scope.dateFrom,scope.dateTo) && Number.isInteger(checkedScope.target) && checkedScope.target >= 0 &&
    checkedScope.target <= 100 && (!map || (!!assessment && !!term));
  const review = result.review;
  const goalScores = prior && review ? classGoalScores(prior,review.students) : {};
  const flaggedGoals = new Set(review?.students.filter(s => {
    const edited = goals[s.student_id]?.trim();
    return s.status === 'reviewed' && edited && !review.allowsInstruction(edited);
  }).map(s => s.student_id) || []);
  const flaggedTerm = review && assessment && !assessment.term && term && !review.allowsInstruction(term,80);
  const missingScope = ixl ? [
    !ixl.classes.length && 'class', !ixl.subjects.length && 'subject', !ixl.grades.length && 'grade',
  ].filter(Boolean) : [];
  const payload = review && {...(prior && {baseline_report_id:prior.id,followup_scores:goalScores}),
    grade:checkedScope.grade,subject:checkedScope.subject,date_from:scope.dateFrom,
    date_to:scope.dateTo,target:checkedScope.target,map_term:assessment ? term : null,
    map_subject:assessment?.subject || null,map_test:assessment?.test || null,
    skills:review.skills.map(({skill,scored,below}) => ({skill,scored,below})),
    students:review.students.map(({student_id,status,ixlItems,rit,map_date}) => {
      const evidence = ixlItems.find(item => item.skill === startingSkills[student_id]) ?? ixlItems[0];
      const goal = evidence ? goals[student_id] ?? growthGoal(evidence.skill,evidence.score,checkedScope.target) : '';
      return {student_id,status,skill:evidence?.skill ?? null,score:evidence?.score ?? null,goal:goal.trim() || null,
        rit,map_date:rit != null ? map_date || null : null};
    })};
  const names = new Map((roster || []).map(s => [s.student_id,s.display_name || ('Class #' + s.class_number)]));
  const evidenceByStudent = new Map(review?.students.map(s => [s.student_id,s.ixlItems]) || []);
  const report = payload && {...payload,baseline_report:prior,
    followup_scores:Object.fromEntries(Object.entries(goalScores).map(([id,item]) => [id,item.score])),
    students:payload.students.map(s => ({...s,student_name:names.get(s.student_id),
    goal:s.status === 'reviewed' && Object.hasOwn(goals,s.student_id) ? goals[s.student_id] : s.goal}))};
  async function save() {
    if (inFlight.current || !payload || waitingForPrior || review.conflicts || flaggedGoals.size || flaggedTerm ||
        !payload.students.some(s => s.status === 'reviewed')) return;
    inFlight.current = true;
    setSaving(true); setNotice('');
    const fingerprint = JSON.stringify(payload);
    if (operation.current?.fingerprint !== fingerprint) operation.current = {fingerprint,id:crypto.randomUUID()};
    try { await onSave({...payload,operation_id:operation.current.id}); }
    catch (err) {
      if (live.current) setNotice(err.message);
    } finally {
      inFlight.current = false;
      if (live.current) setSaving(false);
    }
  }
  function rematch(key,value) {
    const previous = overrides[key] || review.matches.find(m => m.key === key)?.student_id;
    setOverrides(old => ({...old,[key]:value}));
    const omitAffected = old => {
      const updated = {...old};
      delete updated[previous];
      delete updated[value];
      return updated;
    };
    setGoals(omitAffected);
    setStartingSkills(omitAffected);
    setNotice('');
  }
  function changeSkill(id,skill) {
    setStartingSkills(old => ({...old,[id]:skill}));
    setGoals(old => {
      const updated = {...old};
      delete updated[id];
      return updated;
    });
  }
  function retryRoster() {
    resetReview();
    setRosterAttempt(n => n + 1);
  }
  return <div className="space-y-4">
    <section hidden={reviewing} aria-label="Import class results" className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-4 sm:p-6">
      <header><h2 className="font-serif text-2xl">Create a class growth plan</h2>
        <p className="mt-1 text-sm">Use an IXL Score Grid for {className}. An optional MAP assessment adds each learner’s RIT score to their plan.</p></header>
      <div className="grid gap-4 sm:grid-cols-2">
        <div><label className="block font-semibold">Choose IXL CSV
          <input type="file" accept=".csv,text/csv" className={field} onChange={e => readFile('ixl',e.target.files?.[0])}/></label>
          <p className="mt-1 text-sm">In IXL, open Analytics → Scores → Score Grid. Set the filters and choose the export icon beside the report title.</p>
          <a className="mt-1 inline-block text-sm underline" href={guides.ixl} target="_blank" rel="noreferrer">How to download from IXL</a>
          {reading.ixl && <p role="status">Reading the Score Grid…</p>}
          {ixl && <p className="mt-1 text-xs">Score Grid ready.</p>}
          {fileIssue.ixl && <p role="alert">{fileIssue.ixl}</p>}</div>
        <div><label className="block font-semibold">MAP Growth RIT CSV (optional)
          <input key={mapInputKey} type="file" accept=".csv,text/csv" className={field} onChange={e => readFile('map',e.target.files?.[0])}/></label>
          <p className="mt-1 text-sm">Unzip the NWEA export and choose ComboStudentAssessment.csv or AssessmentResults.csv.</p>
          <a className="mt-1 inline-block text-sm underline" href={guides.map} target="_blank" rel="noreferrer">How to export MAP results</a>
          {reading.map && <p role="status">Reading MAP results…</p>}
          {(map || fileIssue.map) && <button type="button" className="ml-3 text-sm underline" onClick={() => {
            setMapInputKey(n => n + 1); readFile('map',null);
          }}>Remove MAP file</button>}
          {fileIssue.map && <p role="alert">{fileIssue.map}</p>}</div>
      </div>
      <p className="text-xs text-[var(--text-mid)]">Lulia reads the files in this browser. Saving keeps the reviewed report with your class.</p>
      {ixl && <fieldset className="space-y-3"><legend className="mb-2 font-semibold">Report scope</legend>
        {missingScope.length > 0 && <p className="text-sm">
          This grid omits {missingScope.join(', ')}.
          {' '}Export one class, subject and skill grade in IXL. The fields below describe any missing filters.
        </p>}
        <div className="grid gap-3 sm:grid-cols-3">
          {!!ixl.classes.length && <ScopeField label="IXL class" options={ixl.classes} value={scope.classLabel} onChange={v => changeScope('classLabel',v)}/>}
          <ScopeField label="IXL subject" options={ixl.subjects} value={scope.subject} maxLength={80} onChange={v => changeScope('subject',v)}/>
          <ScopeField label="IXL grade" options={ixl.grades} value={scope.grade} maxLength={32} onChange={v => changeScope('grade',v)}/>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <label>IXL period start<input type="date" className={field} value={scope.dateFrom} max={scope.dateTo || undefined} onChange={e => changeScope('dateFrom',e.target.value)}/></label>
          <label>IXL period end<input type="date" className={field} value={scope.dateTo} min={scope.dateFrom || undefined} onChange={e => changeScope('dateTo',e.target.value)}/></label>
          <label>SmartScore target<input type="number" min="0" max="100" step="1" className={field} value={scope.target} onChange={e => changeScope('target',e.target.value)}/></label>
        </div>
        {!ixl.dated && <p className="text-xs">Use the dates you selected when exporting this Score Grid. Its entries do not include practice dates.</p>}
      </fieldset>}
      {map && <fieldset className="grid gap-3 sm:grid-cols-2"><legend className="mb-2 font-semibold">MAP assessment</legend>
        <label>Assessment to include<select className={field} value={scope.mapAssessment} onChange={e => {setMapTerm(''); changeScope('mapAssessment',e.target.value);}}>
          <option value="">Choose an assessment</option>
          {map.assessments.map(a => <option key={a.key} value={a.key}>{[a.subject,a.term,a.test,a.cohort].filter(Boolean).join(' · ')}</option>)}
        </select></label>
        {assessment && !assessment.term && <label>MAP testing term<input className={field} value={mapTerm} maxLength={80}
          placeholder="e.g. Fall 2026" onChange={e => setMapTerm(e.target.value)}/></label>}
      </fieldset>}
      {rosterError ? <p role="alert">Couldn’t load the class roster. <Quiet onClick={retryRoster}>Retry roster</Quiet></p>
        : roster === null ? <p role="status">Loading class roster…</p>
        : !roster.length && <div className="space-y-2"><p>Add a class list to match IXL scores to students in {className}.</p>
          {editingRoster
            ? <ClassListEditor classId={classId} onSaved={() => {setEditingRoster(false);retryRoster();}}/>
            : <Quiet onClick={() => setEditingRoster(true)}>Add class list</Quiet>}
        </div>}
      <Primary disabled={!ready} onClick={() => setReviewing(true)}>Review class plan</Primary>
    </section>
    {reviewing && <><Quiet disabled={saving} onClick={() => setReviewing(false)}>Change files or scope</Quiet>
      {result.error && <p role="alert">{result.error}</p>}
      {report && <fieldset disabled={saving} className="min-w-0 space-y-4">
        <RosterMatches matches={review.matches} roster={roster} overrides={overrides} onChange={rematch} conflicts={review.conflicts}/>
        {earlier.length > 0 && <label className="block font-semibold">Compare with saved class goals
          <select className={field} value={priorId || ''} onChange={e => setPriorChoice(e.target.value)}>
            <option value="">Save without a comparison</option>
            {earlier.map(r => <option key={r.id} value={r.id}>{periodLabel(r)} · Target {r.target}</option>)}
          </select></label>}
        {waitingForPrior && (loadedPrior?.id === priorId && loadedPrior.error ?
          <p role="alert">Couldn’t load the earlier goals. <Quiet onClick={() => setPriorAttempt(n => n + 1)}>Retry earlier report</Quiet></p>
          : <p role="status">Loading earlier class goals…</p>)}
        {flaggedTerm && <p role="alert">Use Change files or scope to enter a MAP testing term such as “Fall 2026”. Remove any names or identifiers.</p>}
        {!!(ixl.omitted || ixl.omittedColumns || map?.omitted || review.omittedScores) &&
          <p className="text-sm">{ixl.omitted || 0} incomplete IXL entries, {ixl.omittedColumns || 0} omitted IXL columns,
            {' '}{map?.omitted || 0} incomplete MAP entries, and {review.omittedScores || 0} conflicting or unusable scores excluded.</p>}
        <ClassGrowthReport report={report} className={className} evidenceByStudent={evidenceByStudent} onSkillChange={changeSkill} flaggedGoals={flaggedGoals}
          onGoalChange={(id,value) => setGoals(old => ({...old,[id]:value}))}/>
        <Primary disabled={saving || waitingForPrior || !!review.conflicts || !!flaggedGoals.size || !!flaggedTerm || !report.students.some(s => s.status === 'reviewed')} onClick={save}>
          {saving ? 'Saving class report…' : 'Save class growth report'}
        </Primary>
        {!!notice && <p role="alert">{notice} <Quiet onClick={retryRoster}>Check current roster</Quiet></p>}
      </fieldset>}
    </>}
  </div>;
}
