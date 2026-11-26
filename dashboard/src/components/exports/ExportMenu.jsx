'use client';

import { useEffect, useRef, useState } from 'react';
import { ChevronDown, ExternalLink, FileDown, Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';

const PLACES = { doc: 'Google Docs', slides: 'Google Slides', sheet: 'Google Sheets', form: 'Google Forms',
  student_slides: 'Google Slides' };

/** A readable sentence from an apiFetch error ("API 409: {...}"). */
export function errorText(error, fallback = 'That did not work. Try again.') {
  const match = String(error?.message ?? '').match(/^API (\d+): ([\s\S]*)$/);
  if (!match) return fallback;
  try {
    const body = JSON.parse(match[2]);
    const detail = body?.detail;
    const text = (typeof detail === 'string' ? detail : detail?.message) || body?.error;
    return typeof text === 'string' && text.length <= 400 ? text : fallback;
  } catch {
    return fallback;
  }
}

function errorCode(error) {
  const match = String(error?.message ?? '').match(/^API \d+: ([\s\S]*)$/);
  try { return JSON.parse(match?.[1] ?? '{}')?.detail?.code || ''; } catch { return ''; }
}

/**
 * The other ways to take a sheet or a deck away: Word or PowerPoint files to
 * download, and (when the server has Google Drive switched on) a Google Doc,
 * Google Slides or a Google Form saved straight into the teacher's Drive. A first
 * save asks Google for permission on the spot and finishes after coming back.
 */
export default function ExportMenu({ assignmentId, isDeck = false, variant = 'student', className = '', style, label = 'More',
  studentSlidesOnly = false, initiallyOpen = false }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const [drive, setDrive] = useState(null);
  const ref = useRef(null);

  useEffect(() => { if (initiallyOpen) setOpen(true); }, [assignmentId, initiallyOpen]);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDrive(providers.drive || null); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const away = (event) => { if (ref.current && !ref.current.contains(event.target)) setOpen(false); };
    document.addEventListener('mousedown', away);
    return () => document.removeEventListener('mousedown', away);
  }, [open]);

  // Back from Google's permission page: finish the save that asked for it.
  useEffect(() => {
    if (!assignmentId) return;
    const resume = takeResume((r) => r?.type === 'export' && r.assignment_id === assignmentId);
    if (resume) saveToGoogle(resume.kind, resume.variant);
  }, [assignmentId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function download(kind, style = 'editable') {
    setOpen(false); setBusy(kind); setResult(null);
    try {
      const path = kind === 'docx'
        ? `/api/v1/assignments/${assignmentId}/docx?variant=${variant}&download=1`
        : kind === 'student_slides'
          ? `/api/v1/assignments/${assignmentId}/student-slides?download=1`
          : `/api/v1/assignments/${assignmentId}/pptx?variant=${variant}&download=1&style=${style}`;
      const r = await apiFetch(path);
      const url = r?.docx_url || r?.pptx_url;
      if (url) {
        // The link answers with a download, so the page stays where it is.
        const link = document.createElement('a');
        link.href = url;
        link.rel = 'noopener';
        document.body.appendChild(link);
        link.click();
        link.remove();
      } else {
        setResult({ error: true, message: 'That file is not ready yet.' });
      }
    } catch (e) {
      setResult({ error: true, message: errorText(e) });
    } finally {
      setBusy(null);
    }
  }

  async function saveToGoogle(kind, chosen = variant) {
    setOpen(false); setBusy(kind); setResult(null);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST',
        body: JSON.stringify({ kind, assignment_id: assignmentId, variant: chosen }),
      });
      if (kind === 'form') {
        const parts = [r.existing ? 'This sheet already has a Google Form.' : 'Google Form made.'];
        if (!r.existing) {
          parts.push(`${r.graded} question${r.graded === 1 ? '' : 's'} mark themselves${r.manual ? `, ${r.manual} for you to mark in Forms` : ''}.`);
          if (r.pictures_missing) parts.push(`${r.pictures_missing} drawing${r.pictures_missing === 1 ? '' : 's'} could not go in; check the Form.`);
        }
        setResult({ message: parts.join(' '), url: r.url, link: 'Open the Form' });
      } else {
        setResult({ message: r.existing ? `Already in your Google Drive.` : `Saved to ${PLACES[kind]}.`, url: r.url, link: `Open in ${PLACES[kind]}` });
      }
    } catch (e) {
      const code = errorCode(e);
      if (code === 'disconnected' || code === 'reconnect') {
        try {
          await connectAndReturn('drive', { resume: { type: 'export', kind, assignment_id: assignmentId, variant: chosen } });
          return;
        } catch (inner) {
          setResult({ error: true, message: errorText(inner, 'Google could not be reached. Try again.') });
        }
      } else {
        setResult({ error: true, message: errorText(e) });
      }
    } finally {
      setBusy(null);
    }
  }

  const google = drive?.enabled;
  // Student slides (Phase 85): the sheet as a Chromebook activity students type into.
  const studentSlides = variant !== 'teacher' ? [
    { key: 'student-slides', label: 'Student slides for Chromebooks (PowerPoint)', run: () => download('student_slides') },
    google && { key: 'student-slides-google', label: 'Student slides to Google Slides', run: () => saveToGoogle('student_slides') },
  ] : [];
  const items = studentSlidesOnly ? studentSlides : isDeck
    ? [
      { key: 'pptx-edit', label: 'PowerPoint you can edit', run: () => download('pptx', 'editable') },
      { key: 'pptx-look', label: 'PowerPoint, exact look (pictures)', run: () => download('pptx', 'pictures') },
      google && { key: 'slides', label: 'Save to Google Slides', run: () => saveToGoogle('slides') },
    ]
    : [
      { key: 'docx', label: variant === 'teacher' ? 'Word file with the key' : 'Word file', run: () => download('docx') },
      google && { key: 'doc', label: 'Save to Google Docs', run: () => saveToGoogle('doc') },
      google && variant !== 'teacher' && { key: 'form', label: 'Make a Google Form quiz', run: () => saveToGoogle('form', 'student') },
      ...studentSlides,
    ];

  return (
    <div ref={ref} className="relative">
      <button type="button" disabled={!!busy} onClick={() => setOpen((o) => !o)} className={className} style={style}
        aria-haspopup="menu" aria-expanded={open}>
        {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileDown className="w-3.5 h-3.5" />}
        {busy === 'form' ? 'Making the Form…' : busy ? 'Getting it ready…' : label}
        <ChevronDown className="w-3.5 h-3.5" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-1 min-w-[230px] overflow-hidden rounded-xl"
          style={{ background: 'var(--warm-card, #fff)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 8px 24px rgba(60,40,20,0.15)' }}>
          {items.filter(Boolean).map((item) => (
            <button key={item.key} type="button" role="menuitem" onClick={item.run}
              className="block w-full px-4 py-2.5 text-left text-[13px]"
              style={{ color: 'var(--text-dark, #1C1917)', background: 'transparent', border: 'none' }}
              onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--cream, #FFF7ED)'; }}
              onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent'; }}>
              {item.label}
            </button>
          ))}
        </div>
      )}
      {result && (
        <div role="status" className="absolute right-0 z-40 mt-1 w-[280px] rounded-xl p-3 text-[12px]"
          style={{ background: result.error ? 'var(--amber-bg, #FEF3C7)' : 'var(--warm-card, #fff)', color: result.error ? 'var(--amber, #B45309)' : 'var(--text-dark, #1C1917)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 8px 24px rgba(60,40,20,0.12)' }}>
          <button type="button" aria-label="Close" onClick={() => setResult(null)} className="float-right ml-2" style={{ background: 'transparent', border: 'none' }}>
            <X className="w-3.5 h-3.5" />
          </button>
          <p>{result.message}</p>
          {result.url && (
            <a href={result.url} target="_blank" rel="noopener noreferrer" className="mt-1.5 inline-flex items-center gap-1 font-bold underline">
              {result.link} <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </div>
      )}
    </div>
  );
}
