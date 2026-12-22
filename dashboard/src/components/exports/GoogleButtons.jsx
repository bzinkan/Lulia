'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { destinationReview } from '@/lib/exportReview.mjs';
import { Check, Copy, ExternalLink, Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import GoogleIcon from '@/components/GoogleIcon';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { googleChoicesFor, googleResult, needsGooglePermission, needsOkLine, savingLabel } from '@/lib/googleChoices.mjs';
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
 * presses one from elsewhere, such as a button in the Create thread, and `onRan` hears
 * that it was pressed. A `quiet` run is one Lulia started by itself (a quiz asked for as a
 * Google Form, Phase 200): it never opens Google's permission page, it says to press the button.
 */
export default function GoogleButtons({
  assignmentId, templateId, review = null, deckId = null, onMakeSlides = null, highlight = null, run = null, onRan = null,
  label = 'Google', className = '', disabled = false,
}) {
  const [drive, setDrive] = useState(null);
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const [copied, setCopied] = useState(false);
  const ran = useRef(null);
  const reviewId = useId();
  const guidance = (kind) => destinationReview(kind, { review, guide: templateId === 'teacher_guide' });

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
    press(run.kind, !!run.quiet);
    onRan?.(run.nonce);
  }, [run?.nonce, assignmentId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function save(kind, target, quiet = false) {
    if (guidance(kind).blocked) {
      setResult({ error: true, message: guidance(kind).detail });
      return;
    }
    setBusy(kind); setResult(null); setCopied(false);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST',
        body: JSON.stringify({ kind, assignment_id: target, variant: 'student' }),
      });
      setResult({ ...googleResult(kind, r), kind });
    } catch (e) {
      if (needsGooglePermission(e) && quiet) {
        // Nobody pressed anything, so Google's page is not opened: the teacher is told which button asks.
        setResult({ error: true, message: needsOkLine(kind) });
      } else if (needsGooglePermission(e)) {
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

  async function copyStudentLink(link) {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch { /* the Form's own Send button has the link too */ }
  }

  async function press(kind, quiet = false) {
    const choice = googleChoicesFor(templateId).find((c) => c.kind === kind);
    if (!choice || busy) return;
    if (!choice.needsDeck) return save(kind, assignmentId, quiet);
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
  const formReview = review?.form && choices.some((choice) => choice.kind === 'form') ? guidance('form') : null;

  return (
    <div role="group" className={`flex flex-wrap items-center gap-1.5 ${className}`} aria-label="Save to Google">
      <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>{label}</span>
      {choices.map((choice) => {
        const marked = highlight === choice.kind || (highlight === 'slides' && choice.kind === 'student_slides');
        const buttonLabel = choice.needsDeck && deckId ? 'Save teaching deck' : choice.label;
        const working = busy === choice.kind || (busy === 'making' && choice.needsDeck)
          || (busy === 'slides' && choice.needsDeck);
        return (
          <button key={choice.kind} type="button" disabled={disabled || !!busy || guidance(choice.kind).blocked}
            title={guidance(choice.kind).detail} aria-describedby={choice.kind === 'form' && formReview ? reviewId : undefined}
            onClick={() => press(choice.kind)}
            className={`${marked ? 'action-primary ' : ''}inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-bold disabled:opacity-50`}
            style={marked ? { border: 'none' } : { background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
            {working ? <Loader2 className="w-4 h-4 animate-spin" /> : <GoogleIcon product={choice.kind} size={16} onColor={marked} />}
            {working && busy === 'making' ? 'Making slides…' : working ? savingLabel(busy) : buttonLabel}
          </button>
        );
      })}
      {formReview && (
        <p id={reviewId} className="basis-full text-[12px] leading-snug" style={{ color: 'var(--text-mid)' }}>
          <strong>{formReview.blocked ? 'Google Form unavailable.' : 'Google Form quiz.'}</strong> {formReview.detail}
        </p>
      )}
      {result && !result.error && result.url && (
        // What was made, on a line of its own with a button to open it: a teacher who asked for a Google Form
        // looks for the Form, not for a note beside the buttons.
        <div role="status" className="basis-full flex flex-wrap items-center gap-2 text-[13px] rounded-xl px-3 py-2"
          style={{ background: 'var(--sage-bg, #E8F1EC)', color: 'var(--text-dark)', border: '1px solid var(--sage, #6BA08A)' }}>
          <Check className="w-4 h-4 shrink-0" style={{ color: 'var(--sage, #6BA08A)' }} />
          <span className="min-w-0 flex-1">{result.message}</span>
          <a href={result.url} target="_blank" rel="noopener noreferrer"
            className="action-primary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[12.5px] font-bold" style={{ border: 'none' }}>
            <GoogleIcon product={result.kind} size={16} onColor /> {result.link} <ExternalLink className="w-3.5 h-3.5" />
          </a>
          {result.student && (
            <button type="button" onClick={() => copyStudentLink(result.student)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[12.5px] font-bold"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
              <Copy className="w-3.5 h-3.5" /> {copied ? 'Copied' : 'Copy student link'}
            </button>
          )}
          <button type="button" aria-label="Close" onClick={() => setResult(null)} style={{ background: 'transparent', border: 'none' }}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {result && (result.error || !result.url) && (
        <span role="status" className="inline-flex flex-wrap items-center gap-1.5 text-[12px] rounded-lg px-2 py-1"
          style={{ background: result.error ? 'var(--amber-bg, #FEF3C7)' : 'var(--cream)', color: result.error ? 'var(--amber, #B45309)' : 'var(--text-dark)' }}>
          {result.message}
          <button type="button" aria-label="Close" onClick={() => setResult(null)} style={{ background: 'transparent', border: 'none' }}>
            <X className="w-3 h-3" />
          </button>
        </span>
      )}
    </div>
  );
}
