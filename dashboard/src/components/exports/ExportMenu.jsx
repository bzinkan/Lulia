'use client';

import { destinationReview, instructorFiles } from '@/lib/exportReview.mjs';
import ExportIcon from '@/components/exports/ExportIcon';
import ExportPopover from '@/components/exports/ExportPopover';
import { useEffect, useRef, useState } from 'react';
import { ChevronDown, ExternalLink, FileDown, Loader2, X } from 'lucide-react';
import { apiFetch, apiRequest, sessionEpoch } from '@/lib/api';
import GoogleIcon from '@/components/GoogleIcon';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { googleResult, needsGooglePermission } from '@/lib/googleChoices.mjs';

// Menu keys identify the destination, even when two options start from the same material.
export function ExportItems({ items }) {
  return items.filter(Boolean).map((item) => (
    <button key={item.key} type="button" role="menuitem" aria-disabled={item.blocked || undefined}
      onClick={item.blocked ? undefined : item.run}
      className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-[13px] text-[var(--text-dark)] hover:bg-[var(--cream)] focus-visible:bg-[var(--cream)]">
      <ExportIcon product={item.key}
        fallback={<FileDown aria-hidden="true" size={18} className="shrink-0 text-[var(--text-mid)]" />} />
      <span className="min-w-0 leading-snug">
        <span className={item.detail ? 'font-bold' : ''}>{item.label}</span>
        {item.detail && <span className="mt-0.5 block whitespace-normal text-[12px] font-normal"
          style={{ color: item.blocked ? 'var(--coral-dark, #9B3928)' : 'var(--text-mid)' }}>
          {item.blocked && <strong>Unavailable. </strong>}{item.detail}
        </span>}
      </span>
    </button>
  ));
}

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

/**
 * The other ways to take a sheet or a deck away: Word or PowerPoint files to
 * download, and (when the server has Google Drive switched on) a Google Doc,
 * Google Slides or a Google Form saved straight into the teacher's Drive. A first
 * save asks Google for permission on the spot and finishes after coming back.
 */
export default function ExportMenu({ assignmentId, review = null, qtiPilot = false, moodlePilot = false, isDeck = false, variant = 'student', className = '', style, label = 'More',
  studentSlidesOnly = false, initiallyOpen = false, wanted = null, keyTerms = false }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const [drive, setDrive] = useState(null);
  const ref = useRef(null);
  const toggle = useRef(null);
  const context = { review, variant, keyTerms };
  const guidance = (key) => destinationReview(key, context);

  function moveInMenu(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      setOpen(false);
      toggle.current?.focus();
      return;
    }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const options = [...event.currentTarget.querySelectorAll('[role="menuitem"]')];
    const here = options.indexOf(document.activeElement);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1
      : (here + (event.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
    options[next]?.focus();
  }

  useEffect(() => { if (initiallyOpen) setOpen(true); }, [assignmentId, initiallyOpen]);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDrive(providers.drive || null); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    ref.current?.querySelector('[role="menuitem"]')?.focus({ preventScroll: true });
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
      if (Object.hasOwn(instructorFiles, kind)) {
        const info = instructorFiles[kind];
        const started = sessionEpoch();
        const response = await apiRequest(`/api/v1/assignments/${assignmentId}/${kind}`);
        const blob = await response.blob();
        if (sessionEpoch() !== started) return;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = info.file;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
        setResult({ message: info.message });
        return;
      }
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
    if (guidance(kind).blocked) {
      setResult({ error: true, message: guidance(kind).detail });
      return;
    }
    setOpen(false); setBusy(kind); setResult(null);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST',
        body: JSON.stringify({ kind, assignment_id: assignmentId, variant: chosen }),
      });
      setResult({ ...googleResult(kind, r), kind });
    } catch (e) {
      if (needsGooglePermission(e)) {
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
    { key: 'student-slides-pptx', label: 'Student slides for Chromebooks (PowerPoint)', run: () => download('student_slides') },
    google && { key: 'student_slides', label: 'Student slides to Google Slides', run: () => saveToGoogle('student_slides') },
  ] : [];
  // Key terms (Phase 184) are words and what they mean: a Word file or a Google Doc, never a Form or student slides.
  const items = keyTerms ? [
    { key: 'docx', label: variant === 'teacher' ? 'Word file, teacher copy' : 'Word file', run: () => download('docx') },
    google && { key: 'doc', label: 'Save to Google Docs', run: () => saveToGoogle('doc') },
  ] : studentSlidesOnly ? studentSlides : isDeck
    ? [
      { key: 'pptx-edit', label: 'PowerPoint you can edit', run: () => download('pptx', 'editable') },
      { key: 'pptx-look', label: 'PowerPoint, exact look (pictures)', run: () => download('pptx', 'pictures') },
      google && { key: 'slides', label: 'Save to Google Slides', run: () => saveToGoogle('slides') },
    ]
    : [
      review?.schoology && { key: 'schoology', label: 'Schoology pilot · Private cartridge with answers', run: () => download('schoology') },
      review?.teams && { key: 'teams', label: 'Teams pilot · Word quiz and private scoring guide', run: () => download('teams') },
      moodlePilot && { key: 'moodle', label: 'Moodle pilot · Instructor XML with answers', run: () => download('moodle') },
      qtiPilot && { key: 'qti', label: 'Canvas QTI pilot · Instructor ZIP with answers', run: () => download('qti') },
      { key: 'docx', label: variant === 'teacher' ? 'Word file with the key' : 'Word file', run: () => download('docx') },
      google && { key: 'doc', label: 'Save to Google Docs', run: () => saveToGoogle('doc') },
      google && variant !== 'teacher' && { key: 'form', label: 'Make a Google Form quiz', run: () => saveToGoogle('form', 'student') },
      ...studentSlides,
    ];

  // The file the teacher asked for when they chose what to make (Phase 132), in plain sight beside the menu.
  const first = wanted === 'docx' && !isDeck && !studentSlidesOnly ? { label: variant === 'teacher' ? (keyTerms ? 'Teacher Word file' : 'Word with key') : 'Word file', run: () => download('docx') }
    : wanted === 'pptx' && isDeck ? { label: variant === 'teacher' ? 'PowerPoint with notes' : 'Editable PowerPoint', run: () => download('pptx', 'editable') }
      : wanted === 'pptx' && studentSlidesOnly ? { label: 'PowerPoint', run: () => download('student_slides') } : null;

  return (
    <>
    {first && (
      <button type="button" disabled={!!busy} onClick={first.run}
        title={guidance(wanted === 'docx' ? 'docx' : studentSlidesOnly ? 'student-slides-pptx' : 'pptx-edit').detail}
        className={`action-primary ${className}`} style={{ border: 'none' }}>
        {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ExportIcon product={wanted} size={16} onColor />} {first.label}
      </button>
    )}
    <div ref={ref} className="relative">
      <button ref={toggle} type="button" disabled={!!busy} onClick={() => { setResult(null); setOpen((o) => !o); }} className={className} style={style}
        aria-haspopup="menu" aria-expanded={open}>
        {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileDown className="w-3.5 h-3.5" />}
        {busy === 'form' ? 'Making the Form…' : busy ? 'Getting it ready…' : label}
        <ChevronDown className="w-3.5 h-3.5" />
      </button>
      {open && (
        <ExportPopover role="menu" aria-label="Choose an export format" onKeyDown={moveInMenu}
          className="z-50 mt-1 w-[356px] max-h-[min(65dvh,32rem)] overflow-y-auto overscroll-contain rounded-xl"
          style={{ background: 'var(--warm-card, #fff)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 8px 24px rgba(60,40,20,0.15)' }}>
          <ExportItems items={items.filter(Boolean).map((item) => ({ ...item, ...guidance(item.key) }))} />
        </ExportPopover>
      )}
      {result && (
        <ExportPopover role="status" className="z-40 mt-1 w-[280px] rounded-xl p-3 text-[12px]"
          style={{ background: result.error ? 'var(--amber-bg, #FEF3C7)' : 'var(--warm-card, #fff)', color: result.error ? 'var(--amber, #B45309)' : 'var(--text-dark, #1C1917)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 8px 24px rgba(60,40,20,0.12)' }}>
          <button type="button" aria-label="Close" onClick={() => setResult(null)} className="float-right ml-2" style={{ background: 'transparent', border: 'none' }}>
            <X className="w-3.5 h-3.5" />
          </button>
          <p>{result.message}</p>
          {result.url && (
            <a href={result.url} target="_blank" rel="noopener noreferrer" className="mt-1.5 inline-flex items-center gap-1 font-bold underline">
              <GoogleIcon product={result.kind} size={16} /> {result.link} <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </ExportPopover>
      )}
    </div>
    </>
  );
}
