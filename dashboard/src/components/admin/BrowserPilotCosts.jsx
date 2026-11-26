'use client';
import { useEffect, useState } from 'react';
import { adminFetch } from '@/lib/admin';
import { formatGenerationTime, summarizeTasks, taskCSV } from '@/lib/browserPilotReport.mjs';
import { Card, Empty, ErrorNote, Row } from './AdminUI';

const endpoint = '/api/v1/admin/browser-pilot';
const usd = n => n == null ? '—' : '$' + Number(n).toFixed(4);
function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text],{type}));
  const link = document.createElement('a');
  link.href = url; link.download = name; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function BrowserPilotCosts() {
  const [month,setMonth] = useState(new Date().toISOString().slice(0,7));
  const [rows,setRows] = useState(null);
  const [refresh,setRefresh] = useState(0);
  const [error,setError] = useState('');
  const [notice,setNotice] = useState('');
  const [allowance,setAllowance] = useState('');
  useEffect(() => {
    let current = true;
    setRows(null); setError('');
    if (month) adminFetch(endpoint + '?month=' + month).then(data => {
      if (current) setRows(data.rows);
    }).catch(err => { if (current) setError(err.message); });
    return () => { current = false; };
  },[month,refresh]);
  const stats = summarizeTasks(rows || []);
  const byTeacher = new Map();
  for (const row of rows || []) {
    byTeacher.set(row.teacher_id, (byTeacher.get(row.teacher_id) || 0) + Number(row.projected_credits));
  }
  async function exportCalls() {
    try {
      const data = await adminFetch(endpoint + '?calls=true&month=' + month);
      download('browser-calls-' + month + '.json',JSON.stringify(data.rows,null,2),'application/json');
    } catch (err) { setError(err.message); }
  }
  async function reconcile(input) {
    const file = input.files?.[0];
    if (!file) return;
    try {
      const entries = JSON.parse(await file.text());
      if (!Array.isArray(entries)) throw Error('Choose an exported call list in JSON format.');
      const calls = entries.filter(row => row.billed_usd != null && row.billed_usd !== '')
        .map(({usage_id,billed_usd,billing_reference}) => ({usage_id,billed_usd,billing_reference}));
      if (!calls.length) throw Error('Enter at least one billed amount and its billing reference.');
      const saved = await adminFetch(endpoint + '/reconcile',{method:'POST',body:JSON.stringify({calls})});
      setNotice(saved.matched + ' call charges matched.'); setRefresh(n => n + 1);
    } catch (err) { setError(err.message); }
    input.value = '';
  }
  return <Card title="Browser task pilot" className="mt-5">
    <label className="text-sm">Command start month (UTC) <input type="month" value={month} onChange={e => setMonth(e.target.value)} /></label>
    {error && <ErrorNote>{error}</ErrorNote>}
    {rows && (rows.length ? <>
      <Row label="Completed commands" value={stats.completed + ' of ' + rows.length}/>
      <Row label="Active teachers" value={stats.teachers}/>
      <Row label="Provider calls across all attempts" value={stats.calls}/>
      <Row label="Net wallet credits used" value={stats.credits}/>
      <Row label="Credits for completed materials at current rates" value={stats.projectedCredits}/>
      <Row label="Metered spend across all attempts per completion" value={usd(stats.metered)}/>
      <Row label="Average billed cost of completed tasks" value={usd(stats.actual)}/>
      <p className="text-sm mt-2">Metered spend uses reported tokens and search calls at provider rates. Billed cost uses matched charges for every call on a completed task. {stats.reconciled} of {stats.completed} completed tasks have fully matched charges.</p>
      <div className="mt-3"><label>Test a monthly credit allowance <input type="number" min="1" step="1" value={allowance} onChange={e => setAllowance(e.target.value)}/></label>
        {Number(allowance)>0 && <p className="text-sm">{[...byTeacher.values()].filter(n => n>Number(allowance)).length} of {stats.teachers} teachers would exceed this allowance for the materials they completed through browser tasks.</p>}
      </div>
      <details className="my-3"><summary>Recent commands</summary>
        <div className="overflow-x-auto"><table className="w-full text-left text-sm">
          <thead><tr>{['Workflow','Outcome','Active time','Waiting for teacher','Site steps','Video choice to ready','Calls','Credits used','Metered USD','Billed USD'].map(label => <th key={label} className="p-2">{label}</th>)}</tr></thead>
          <tbody>{rows.slice(-25).reverse().map(row => <tr key={row.task_id}>
            <td className="p-2">{row.kind.replaceAll('_',' ')}<small className="block">{new Date(row.started_at).toLocaleString()}</small></td>
            {[row.outcome,formatGenerationTime(row.active_seconds),formatGenerationTime(row.waiting_seconds),row.site_steps ?? '—',formatGenerationTime(row.generation_seconds),row.calls,row.credits_used,usd(row.metered_usd),usd(row.actual_usd)].map((value,index) => <td key={index} className="p-2">{value}</td>)}
          </tr>)}</tbody>
        </table></div>
      </details>
      <div className="flex gap-4 flex-wrap my-3">
        <button className="underline" onClick={() => download('browser-tasks-' + month + '.csv',taskCSV(rows),'text/csv')}>Download tasks CSV</button>
        <button className="underline" onClick={exportCalls}>Download provider calls</button>
      </div>
      <details><summary>Match provider charges</summary>
        <p className="text-sm my-2">In the exported call list, match provider response IDs to your billing records. Fill in billed_usd and billing_reference for attributable charges, then upload the JSON. Leave unmatched charges blank.</p>
        <input type="file" aria-label="Upload matched call charges" accept=".json,application/json" onChange={e => void reconcile(e.target)}/>
        {notice && <p role="status">{notice}</p>}
      </details>
    </> : <Empty>No browser commands recorded for this month.</Empty>)}
  </Card>;
}
