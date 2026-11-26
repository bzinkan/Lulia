'use client';

import {useEffect, useRef, useState} from 'react';
import {apiFetch} from '@/lib/api';
import {Primary, Quiet} from '@/components/lulia/ItemCard';
import ClassGrowthImportForm from './ClassGrowthImportForm';
import ClassGrowthReport from './ClassGrowthReport';
import {growthReportName} from '@/lib/growthReportLinks.mjs';

function requestError(error, fallback) {
  const body = /\{.*\}$/s.exec(error?.message || '')?.[0];
  if (body) {
    try {
      const {detail} = JSON.parse(body);
      if (typeof detail === 'string') return detail;
      if (Array.isArray(detail) && detail[0]?.msg) return 'Check the report field ' +
        (detail[0].loc || []).slice(1).join(' / ') + '. ' + detail[0].msg;
    } catch { /* Use the action-specific message if the response has no JSON detail. */ }
  }
  return fallback;
}

function printReport(node,className) {
  if (!node) return false;
  const popup = window.open('about:blank','_blank','popup');
  if (!popup) return false;
  popup.opener = null;
  popup.document.title = className + ' growth plan';
  const css = popup.document.createElement('style');
  css.textContent = 'body{font:11pt/1.4 system-ui;margin:1.3rem;color:#2c251f}h2,h3,h4{break-after:avoid;margin-bottom:.25rem}h2,h3{font-family:Georgia,serif}p{margin:.3rem 0}li{margin:.2rem 0}article>section{margin-top:1.3rem}h4{font-size:12pt}.break-inside-avoid{break-inside:avoid;margin:.9rem 0}';
  popup.document.head.append(css);
  popup.document.body.append(popup.document.importNode(node,true));
  popup.addEventListener('afterprint',() => popup.close(),{once:true});
  popup.focus();
  popup.print();
  return true;
}

export default function ClassGrowthReview(props) {
  if (!props.classId) return null;
  return <Workspace key={props.classId} {...props}/>;
}

function Workspace({classId,className,defaultGrade,defaultSubject,initialReportId,onSaved,onMakeMaterial}) {
  const base = '/api/v1/lulia/practice/' + encodeURIComponent(classId) + '/growth-reports';
  const [reports,setReports] = useState(null);
  const [listError,setListError] = useState('');
  const [listAttempt,setListAttempt] = useState(0);
  const [selection,setSelection] = useState(initialReportId || '');
  const [detail,setDetail] = useState(null);
  const [detailError,setDetailError] = useState('');
  const [detailAttempt,setDetailAttempt] = useState(0);
  const [actionError,setActionError] = useState('');
  const [saving,setSaving] = useState(false);
  const [making,setMaking] = useState(false);
  const [savedId,setSavedId] = useState('');
  const reportNode = useRef(null);
  const live = useRef(true);
  const starting = useRef(false);
  useEffect(() => {
    live.current = true;
    return () => {live.current = false;};
  },[]);
  useEffect(() => { setSelection(initialReportId || ''); },[initialReportId]);
  useEffect(() => {
    const ctrl = new AbortController();
    setListError('');
    apiFetch(base,{signal:ctrl.signal}).then(res => {
      if (!ctrl.signal.aborted) setReports(res.reports);
    }).catch(err => {
      if (!ctrl.signal.aborted) setListError(requestError(err,'Couldn’t load saved class reports.'));
    });
    return () => ctrl.abort();
  },[base,listAttempt]);
  useEffect(() => {
    setActionError('');
    setDetailError('');
    if (!selection) {setDetail(null); return;}
    const ctrl = new AbortController();
    apiFetch(base + '/' + encodeURIComponent(selection),{signal:ctrl.signal}).then(res => {
      if (!ctrl.signal.aborted) setDetail(res);
    }).catch(err => {
      if (!ctrl.signal.aborted) setDetailError(requestError(err,'Couldn’t open this class report.'));
    });
    return () => ctrl.abort();
  },[base,selection,detailAttempt]);

  async function save(body) {
    let report;
    setSaving(true);
    try { report = await apiFetch(base,{method:'POST',body:JSON.stringify(body)}); }
    catch (err) { throw new Error(requestError(err,'Couldn’t confirm this save. Try saving the same report again.')); }
    finally { if (live.current) setSaving(false); }
    if (!live.current) return;
    setSavedId(report.id);
    setDetail(report);
    setSelection(report.id);
    setListAttempt(n => n + 1);
    try { await onSaved?.(report); }
    catch { if (live.current) setActionError('Your report is saved. Open Lulia to continue the command.'); }
  }
  async function makeMaterial() {
    if (starting.current || !detail || detail.id !== selection) return;
    starting.current = true;
    setMaking(true); setActionError('');
    try { await onMakeMaterial(detail); }
    catch (err) { if (live.current) setActionError(requestError(err,'Couldn’t start a follow-up worksheet. Try again.')); }
    finally {
      starting.current = false;
      if (live.current) setMaking(false);
    }
  }
  return <div className="space-y-4">
    {selection ? <>
      <div className="flex flex-wrap items-center gap-2">
        <Quiet onClick={() => {setSavedId(''); setSelection('');}}>New class report</Quiet>
        {detail?.id === selection && <>
          <Quiet onClick={() => {if (!printReport(reportNode.current,className)) setActionError('Allow the print window to open, then try again.');}}>
            Print report
          </Quiet>
          {onMakeMaterial && detail.skills.some(s => s.scored >= 5) &&
            <Primary disabled={making} onClick={makeMaterial}>{making ? 'Opening Lulia…' : 'Make a follow-up worksheet'}</Primary>}
        </>}
      </div>
      {savedId === selection && <p role="status">Saved to {className} → Reports → IXL.</p>}
      {actionError && <p role="alert">{actionError}</p>}
      {detail?.id === selection && <div ref={reportNode}><ClassGrowthReport report={detail} className={className}/></div>}
      {detailError ? <p role="alert">{detailError} <Quiet onClick={() => setDetailAttempt(n => n + 1)}>Reload report</Quiet></p>
        : detail?.id !== selection && <p role="status">Opening class report…</p>}
    </> : <ClassGrowthImportForm {...{classId,className,defaultGrade,defaultSubject,reports}} onSave={save}/>}
    <section aria-label="Saved class growth reports" className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-4">
      <h2 className="font-serif text-xl">Saved class reports</h2>
      {listError ? <p role="alert">{listError} <Quiet onClick={() => setListAttempt(n => n + 1)}>Reload saved reports</Quiet></p>
        : reports === null ? <p role="status">Loading saved reports…</p>
        : reports.length === 0 ? <p className="text-sm">No saved growth reports for this class yet.</p>
        : <ul className="divide-y divide-[var(--border)]">{reports.map(report => <li key={report.id}>
          <button type="button" disabled={saving} aria-current={selection === report.id || undefined} className="w-full rounded-lg py-2 text-left text-sm hover:underline"
            onClick={() => {setSavedId('');setSelection(report.id);}}>
            <span className="font-semibold">{growthReportName(report)}</span> · Grade {report.grade}
            <span className="block text-[var(--text-mid)]">{report.reviewed_count} of {report.student_count} learners with IXL scores
              {report.map_term && ' · MAP ' + report.map_term}</span>
          </button>
        </li>)}</ul>}
    </section>
  </div>;
}
