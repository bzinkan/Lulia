'use client';
// The standards a teacher uploaded (Phase 124): a school's, a diocese's, any list in a file. Each file keeps its own place.
import { useEffect, useRef, useState } from 'react';
import { FileUp, Loader2 } from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { totalsLine, uploadText } from '@/lib/standardsShelf.mjs';
import StandardsList, { LoadState } from './StandardsList';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function plain(error, fallback) {
  const text = String(error?.message || '').replace(/^(API|Upload) \d+: /, '');
  try { const body = JSON.parse(text); return body.error || (typeof body.detail === 'string' ? body.detail : '') || fallback; } catch { return fallback; }
}

export default function OwnStandards({ classId, className, version, onOpen, onMark, marking, onChanged }) {
  const [everything, setEverything] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [upload, setUpload] = useState({ step: '', file: null, message: '', hard: false });
  const [said, setSaid] = useState({ text: '', bad: false });
  const [asking, setAsking] = useState('');
  const [busy, setBusy] = useState('');
  const input = useRef(null);
  const newest = useRef(0);

  async function load({ quiet = false } = {}) {
    const mine = (newest.current += 1);
    if (!quiet) { setData(null); setError(false); }
    try {
      const got = await apiFetch(`/api/v1/classes/${classId}/intelligence/curriculum/own-standards${everything ? '?everything=true' : ''}`);
      if (mine === newest.current) { setData(got); setError(false); }
    } catch { if (mine === newest.current && !quiet) setError(true); }
  }
  useEffect(() => { load({ quiet: data !== null }); }, [classId, everything, version]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(file) {
    setUpload({ step: 'reading', file, message: '', hard: false });
    try {
      const form = new FormData();
      form.append('file', file);
      setSaid({ text: uploadText(await apiUpload('/api/v1/upload/standards', form)), bad: false });
      await load({ quiet: true });
      onChanged?.();
    } catch (e) { setSaid({ text: plain(e, 'Lulia couldn’t read that file. Try it again.'), bad: true }); }
    setUpload({ step: '', file: null, message: '', hard: false });
  }

  async function choose(file) {
    if (!file) return;
    setSaid({ text: '', bad: false });
    setUpload({ step: 'checking', file, message: '', hard: false });
    let checked = { proceed: true };
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('upload_type', 'standards');
      checked = await apiUpload('/api/v1/upload/validate', form);
    } catch { /* the check is a help, not a gate */ }
    if (checked.proceed) { await send(file); return; }
    setUpload({ step: 'ask', file, message: checked.message || 'This does not look like a list of standards.', hard: Boolean(checked.hard_reject) });
  }

  async function change(framework, body, text) {
    setBusy(framework.framework_id); setAsking('');
    try {
      await apiFetch(`/api/v1/standards/frameworks/${framework.framework_id}`, { method: 'PATCH', body: JSON.stringify(body) });
      setSaid({ text, bad: false });
      await load({ quiet: true });
      onChanged?.();
    } catch (e) { setSaid({ text: plain(e, 'Lulia couldn’t change that. Try again.'), bad: true }); }
    setBusy('');
  }

  const working = upload.step === 'checking' || upload.step === 'reading';
  const uploader = (
    <div>
      <input ref={input} type="file" accept=".json,.pdf,.docx,.txt" className="sr-only" aria-label="Choose a standards file" tabIndex={-1}
        onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ''; choose(file); }} />
      <button type="button" disabled={working} onClick={() => input.current?.click()} className="action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-60">
        {working ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <FileUp className="w-4 h-4" aria-hidden="true" />}
        {upload.step === 'checking' ? 'Checking the file…' : upload.step === 'reading' ? 'Reading every standard…' : 'Upload standards'}
      </button>
      {upload.step === 'reading' && <p role="status" className="text-[12.5px] mt-2" style={{ color: 'var(--text-mid)' }}>A long file can take a minute.</p>}
      {upload.step === 'ask' && (
        <div role="alert" className="mt-3 rounded-xl px-4 py-3 text-left" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
          <p className="text-[13px] font-bold">{upload.file?.name}</p>
          <p className="text-[13px] mt-1">{upload.message}</p>
          <div className="mt-2 flex gap-3 text-[13px]">
            {!upload.hard && <button type="button" onClick={() => send(upload.file)} className="font-extrabold underline underline-offset-2">Upload anyway</button>}
            <button type="button" onClick={() => setUpload({ step: '', file: null, message: '', hard: false })} className="font-bold underline underline-offset-2">Cancel</button>
          </div>
        </div>
      )}
      {said.text && <p role={said.bad ? 'alert' : 'status'} className="mt-3 text-left rounded-xl px-4 py-3 text-[13px]"
        style={said.bad ? { background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' } : { background: '#E6F0EC', color: 'var(--text-dark)' }}>{said.text}</p>}
    </div>
  );

  if (!data) return <LoadState error={error} onRetry={() => load()} what="your standards" />;
  const { frameworks, removed } = data;
  const total = frameworks.reduce((n, fw) => n + fw.total, 0);
  const here = frameworks.reduce((n, fw) => n + fw.here, 0);

  if (!frameworks.length && !removed.length) {
    return (
      <div className="rounded-card p-8 text-center" style={card}>
        <FileUp className="w-9 h-9 mx-auto mb-3" style={{ color: 'var(--coral)' }} aria-hidden="true" />
        <h2 className="font-serif text-[22px] mb-2" style={{ color: 'var(--text-dark)' }}>Your own standards</h2>
        <p className="text-[14px] mb-5 max-w-md mx-auto" style={{ color: 'var(--text-mid)' }}>
          For {className || 'this class'}, use your school’s or district’s list with codes, wording, grade and subject.
          Leave out student information. Your uploads are private to you and can appear in other matching classes.
          Choose a PDF, DOCX, text or JSON file.
        </p>
        {uploader}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-card p-5" style={card}>
        <p className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{totalsLine(data.totals) || `None of your standards are for ${className || 'this class'}`}</p>
        <p className="text-[13px] mt-0.5 mb-3" style={{ color: 'var(--text-mid)' }}>
          {everything ? 'Every standard you uploaded.' : `Your standards for ${[data.subject, data.class_grade && `grade ${data.class_grade}`].filter(Boolean).join(', ')}.`}
          {total > here && (
            <> <button type="button" onClick={() => setEverything(!everything)} className="font-bold underline underline-offset-2">
              {everything ? 'Show this class’s only' : `Show all ${total}`}
            </button></>
          )}
        </p>
        {uploader}
      </div>

      {frameworks.map((fw) => (
        <section key={fw.framework_id} aria-label={fw.name} className="space-y-3">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>{fw.name}</h2>
            <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{[fw.authority, `${fw.total} ${fw.total === 1 ? 'standard' : 'standards'}`].filter(Boolean).join(' · ')}</span>
            {asking === fw.framework_id ? (
              <span className="text-[12.5px]" style={{ color: 'var(--text-dark)' }}>
                Take these off every class? You can bring them back.{' '}
                <button type="button" onClick={() => change(fw, { active: false }, `${fw.name} is off your classes. You can bring it back below.`)} className="font-extrabold underline underline-offset-2">Remove</button>{' '}
                <button type="button" onClick={() => setAsking('')} className="font-bold underline underline-offset-2">Keep</button>
              </span>
            ) : (
              <button type="button" disabled={Boolean(busy)} onClick={() => setAsking(fw.framework_id)} className="text-[12.5px] font-bold underline underline-offset-2 disabled:opacity-60" style={{ color: 'var(--text-mid)' }}>Remove</button>
            )}
          </div>
          {fw.units.length > 0
            ? <StandardsList units={fw.units} onOpen={onOpen} onMark={onMark} marking={marking} />
            : <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>None of these are for this class’s subject and grade.</p>}
        </section>
      ))}

      {removed.length > 0 && (
        <div className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
          <p className="font-bold">Removed</p>
          <ul>
            {removed.map((fw) => (
              <li key={fw.framework_id}>{fw.name} ({fw.total}){' '}
                <button type="button" disabled={Boolean(busy)} onClick={() => change(fw, { active: true }, `${fw.name} is back.`)} className="font-bold underline underline-offset-2 disabled:opacity-60">Bring back</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
