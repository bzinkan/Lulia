'use client';

import { useEffect, useRef, useState } from 'react';
import { ExternalLink, Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { googleChoicesFor, googleResult, needsGooglePermission } from '@/lib/googleChoices.mjs';
import { errorText } from './ExportMenu';

/**
 * A material's Google buttons in plain sight (Phase 90): Google Form, Google Doc and
 * Google Slides for a sheet, Google Slides for a deck. Hidden when the server has
 * Google Drive switched off. A first save asks Google for permission on the spot and
 * finishes after coming back.
 *
 * Saving a sheet as student slides uses its existing questions. The separate teaching
 * slides button saves `deckId` or asks `onMakeSlides` to create a deck first.
 * `highlight` marks the button the teacher asked for; `run` ({kind, assignmentId, nonce})
 * presses one from elsewhere, such as a button in the Create thread.
 */
export default function GoogleButtons({
  assignmentId, templateId, deckId = null, onMakeSlides = null, highlight = null, run = null,
  label = 'Google', className = '', disabled = false,
}) {
  const [drive, setDrive] = useState(null);
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const ran = useRef(null);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDrive(providers.drive || null); });
    return () => { live = false; };
  }, []);

  // Back from Google's permission page: finish the save that asked for it.
  useEffect(() => {
    if (!assignmentId) return;
    const resume = takeResume((r) => r?.type === 'google_button' && r.source_id === assignmentId);
    if (resume) save(resume.kind, resume.assignment_id);
  }, [assignmentId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!run?.nonce || ran.current === run.nonce || run.assignmentId !== assignmentId) return;
    ran.current = run.nonce;
    press(run.kind);
  }, [run?.nonce, assignmentId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function save(kind, target) {
    setBusy(kind); setResult(null);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST',
        body: JSON.stringify({ kind, assignment_id: target, variant: 'student' }),
      });
      setResult(googleResult(kind, r));
    } catch (e) {
      if (needsGooglePermission(e)) {
        try {
          await connectAndReturn('drive', {
            resume: { type: 'google_button', kind, assignment_id: target, source_id: assignmentId },
          });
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

  async function press(kind) {
    const choice = googleChoicesFor(templateId).find((c) => c.kind === kind);
    if (!choice || busy) return;
    if (!choice.needsDeck) return save(kind, assignmentId);
    if (deckId) return save('slides', deckId);
    if (!onMakeSlides) return undefined;
    setBusy('making'); setResult(null);
    let made = null;
    try {
      made = await onMakeSlides();
    } catch (e) {
      setResult({ error: true, message: errorText(e, 'Lulia could not make slides for that sheet.') });
    }
    setBusy(null);
    if (made) return save('slides', made);
    return undefined;
  }

  // Offer the separate teaching deck action where a deck can be opened or made.
  const choices = googleChoicesFor(templateId).filter((c) => !c.needsDeck || deckId || onMakeSlides);
  if (!drive?.enabled || !assignmentId || !choices.length) return null;

  return (
    <div role="group" className={`flex flex-wrap items-center gap-1.5 ${className}`} aria-label="Save to Google">
      <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>{label}</span>
      {choices.map((choice) => {
        const marked = highlight === choice.kind || (highlight === 'slides' && choice.kind === 'student_slides');
        const buttonLabel = choice.needsDeck && deckId ? 'Save teaching deck' : choice.label;
        const working = busy === choice.kind || (busy === 'making' && choice.needsDeck)
          || (busy === 'slides' && choice.needsDeck);
        return (
          <button key={choice.kind} type="button" disabled={disabled || !!busy} onClick={() => press(choice.kind)}
            className={`${marked ? 'action-primary ' : ''}inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-bold disabled:opacity-50`}
            style={marked ? { border: 'none' } : { background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
            {working && <Loader2 className="w-3 h-3 animate-spin" />}
            {working && busy === 'making' ? 'Making slides…' : working ? 'Saving…' : buttonLabel}
          </button>
        );
      })}
      {result && (
        <span role="status" className="inline-flex flex-wrap items-center gap-1.5 text-[12px] rounded-lg px-2 py-1"
          style={{ background: result.error ? 'var(--amber-bg, #FEF3C7)' : 'var(--cream)', color: result.error ? 'var(--amber, #B45309)' : 'var(--text-dark)' }}>
          {result.message}
          {result.url && (
            <a href={result.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-bold underline">
              {result.link} <ExternalLink className="w-3 h-3" />
            </a>
          )}
          <button type="button" aria-label="Close" onClick={() => setResult(null)} style={{ background: 'transparent', border: 'none' }}>
            <X className="w-3 h-3" />
          </button>
        </span>
      )}
    </div>
  );
}
