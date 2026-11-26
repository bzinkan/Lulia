'use client';

import { useMemo, useRef, useState } from 'react';
import { catalog, supportedReports } from './reportEvidence.mjs';
import { MAX_EXPORT_BYTES, approvedBrowserFact, parseReportExport, rankReportNeeds, summarizeReportExport, validReportPeriod } from './reportImport.mjs';

const INPUT = 'mt-1 block w-full rounded-lg border border-[var(--border)] bg-white px-2 py-1.5 text-sm';
const SKILLS = Object.values(catalog).map(([label]) => label).sort();
const numeric = value => value === '' ? NaN : Number(value);

export default function ReportFileReview({ className, allowedProviders = [], onUseBrowserEvidence }) {
  const providers = allowedProviders.filter(id => id === 'ixl' || id === 'quill');
  const [choice, setChoice] = useState('');
  const provider = providers.includes(choice) ? choice : providers[0];
  if (!provider || !onUseBrowserEvidence) return null;
  return (
    <section aria-label="Class report evidence" className="space-y-3 rounded-xl border border-[var(--border)] p-3">
      <h3 className="font-semibold">Use class results with Lulia</h3>
      <label className="block text-sm">Source
        <select className={INPUT} value={provider} onChange={e => setChoice(e.target.value)}>
          {providers.map(id => <option key={id} value={id}>{supportedReports[id].name}</option>)}
        </select>
      </label>
      <EvidenceForm key={provider} provider={provider} className={className} onUse={onUseBrowserEvidence} />
    </section>
  );
}

function EvidenceForm({ provider, className, onUse }) {
  const [method, setMethod] = useState('csv');
  const [data, setData] = useState(null);
  const [sourceClass, setSourceClass] = useState('');
  const [item, setItem] = useState('');
  const [skill, setSkill] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [target, setTarget] = useState('80');
  const [below, setBelow] = useState('');
  const [scored, setScored] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const request = useRef(0);
  const destination = className || 'the selected Lulia class';
  const source = supportedReports[provider].name;
  const classSelected = data && (!data.classes.length || data.classes.includes(sourceClass));
  const items = useMemo(() => !classSelected ? [] : [...new Set(data.records
    .filter(row => row.classLabel === sourceClass).map(row => row.skill))].sort(), [data, sourceClass, classSelected]);
  const chosenItem = items.length === 1 ? items[0] : item;
  const validRange = validReportPeriod(from, to) && Number.isFinite(numeric(target)) && numeric(target) >= 0 && numeric(target) <= 100;
  const top = useMemo(() => {
    if (method !== 'csv' || !classSelected || !validRange) return null;
    return rankReportNeeds(data, { classLabel: sourceClass, dateFrom: from, dateTo: to, target: numeric(target) })[0];
  }, [method, classSelected, validRange, data, sourceClass, from, to, target]);
  const summary = useMemo(() => {
    if (method !== 'csv' || !classSelected || !items.includes(chosenItem) || !validRange) return null;
    return summarizeReportExport(data, { classLabel: sourceClass, skill: chosenItem, dateFrom: from, dateTo: to, target: numeric(target) });
  }, [method, classSelected, validRange, items, chosenItem, from, to, target, data, sourceClass]);
  const numerator = method === 'csv' ? summary?.numerator : numeric(below);
  const denominator = method === 'csv' ? summary?.denominator : numeric(scored);
  const fact = approvedBrowserFact({ source: provider, method, skill, numerator, denominator, dateFrom: from, dateTo: to, target: numeric(target) });
  async function chooseFile(e) {
    const file = e.target.files?.[0];
    const serial = ++request.current;
    setData(null); setSourceClass(''); setItem(''); setSkill(''); setFrom(''); setTo(''); setNotice('');
    if (!file) return;
    try {
      if (file.size > MAX_EXPORT_BYTES) throw new Error('Choose a CSV smaller than 5 MB.');
      const parsed = parseReportExport(provider, await file.text());
      if (request.current !== serial) return;
      setData(parsed);
      if (parsed.classes.length === 1) setSourceClass(parsed.classes[0]);
    } catch (error) {
      if (request.current === serial) setNotice(error.message || 'This file could not be read.');
    }
  }
  async function useEvidence() {
    if (!fact || busy) return;
    setBusy(true);
    try {
      const accepted = await onUse(fact);
      setNotice(accepted === false ? 'The task could not accept this summary.' : 'Added the reviewed class totals to your task.');
    } catch {
      setNotice('The task could not accept this summary.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <fieldset disabled={busy} className="space-y-3 text-sm">
      <label className="block">Evidence
        <select className={INPUT} value={method} onChange={e => { setMethod(e.target.value); setNotice(''); }}>
          <option value="csv">{provider === 'ixl' ? 'Score Grid CSV' : 'Quill Premium Data Export CSV'}</option>
          <option value="teacher">Enter class totals from my report</option>
        </select>
      </label>
      {method === 'csv' && <>
        <label className="block">Choose a local CSV<input type="file" className={INPUT} accept=".csv,text/csv" onChange={chooseFile} /></label>
        {data?.classes.length > 0 && <label className="block">Class in the export
          <select className={INPUT} value={sourceClass} onChange={e => { setSourceClass(e.target.value); setItem(''); setSkill(''); }}>
            <option value="">Choose a class</option>
            {data.classes.map(label => <option key={label}>{label}</option>)}
          </select>
        </label>}
        {data?.omittedColumns > 0 && <p role="status">{data.omittedColumns} unnamed or unrecognized result column(s) were omitted. Check the source export before using its counts.</p>}
        {classSelected && <label className="block">Skill or activity in this export
          <select className={INPUT} value={chosenItem} onChange={e => { setItem(e.target.value); setSkill(''); }}>
            <option value="">Choose a report item</option>
            {items.map(label => <option key={label}>{label}</option>)}
          </select>
        </label>}
      </>}
      {(method === 'teacher' || classSelected) && <>
        <label className="block">Instructional skill to share
          <select className={INPUT} value={skill} onChange={e => setSkill(e.target.value)}>
            <option value="">Match the report item to a skill</option>
            {SKILLS.map(label => <option key={label}>{label}</option>)}
            <option value="unavailable">My skill isn’t listed</option>
          </select>
        </label>
        {skill === 'unavailable' && <p>This pilot can share counts for the listed skills. You can still ask Lulia to make material on your topic.</p>}
        {method === 'csv' && (!data.dated || !data.classes.length) && <p>
          {!data.classes.length && 'This export has no class column. Check that every row belongs to the selected Lulia class. '}
          {!data.dated && 'This export has no row dates. Enter the period selected in the original report.'}
        </p>}
        <div className="grid grid-cols-2 gap-2">
          <label>From<input type="date" className={INPUT} value={from} max={to || undefined} onChange={e => setFrom(e.target.value)} /></label>
          <label>Through<input type="date" className={INPUT} value={to} min={from || undefined} onChange={e => setTo(e.target.value)} /></label>
        </div>
        <label className="block">{provider === 'ixl' ? 'SmartScore target' : 'Target percent correct'}
          <input className={INPUT} type="number" min="0" max="100" value={target} onChange={e => setTarget(e.target.value)} />
        </label>
        {top && <div className="rounded-lg bg-[var(--warm-bg)] p-3">
          <p><strong>{top.skill}</strong> has the most learners below target in this export: {top.numerator} of {top.denominator} with scores.</p>
          <button type="button" className="mt-1 font-semibold underline" onClick={() => { setItem(top.skill); setSkill(top.instructionalSkill); }}>
            Review this item
          </button>
        </div>}
        {method === 'teacher' && <div className="grid grid-cols-2 gap-2">
          <label>Learners below target<input className={INPUT} type="number" min="0" step="1" value={below} onChange={e => setBelow(e.target.value)} /></label>
          <label>Learners with scores<input className={INPUT} type="number" min="5" max="999" step="1" value={scored} onChange={e => setScored(e.target.value)} /></label>
        </div>}
        {summary && <div aria-live="polite">
          <p>{summary.numerator} of {summary.denominator} scored learners below target.</p>
          {(summary.unscored + summary.invalidDate + summary.ambiguous + data.omitted > 0) && <p>
            Excluded: {summary.unscored} without scores, {summary.ambiguous} ambiguous entries, {summary.invalidDate} undated entries, {data.omitted} incomplete entries in the export.
          </p>}
          {data.dated && <p>For repeat attempts with a student ID, Lulia uses the latest scored day in the selected period.</p>}
        </div>}
        <p>{fact ? source + ' · ' + skill + ' · ' + numerator + ' of ' + denominator + ' below ' + target + ' · ' + from + ' through ' + to + ' · ' + destination
          : 'Choose a skill and report dates. A class summary needs at least five scored learners.'}</p>
        <button type="button" disabled={!fact || busy} onClick={useEvidence}
          className="rounded-lg bg-[#a84934] px-3 py-2 font-semibold text-white disabled:opacity-50">Confirm and use class summary</button>
      </>}
      {notice && <p role="status">{notice}</p>}
    </fieldset>
  );
}
