'use client';
import ExportIcon from '@/components/exports/ExportIcon';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import {
  Printer, FileDown, KeyRound, ExternalLink, Loader2, AlertCircle, Sparkles, FileText, Check, Flag, ShieldCheck, Palette,
  Copy,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import UseInClass from '@/components/UseInClass';
import PrintDialog from '@/components/PrintDialog';
import { generationDelayed } from '@/lib/generationProgress.mjs';
import ExportMenu from '@/components/exports/ExportMenu';
import GoogleButtons from '@/components/exports/GoogleButtons';
import AssessmentReview from '@/components/create/AssessmentReview';
import { assessmentReview } from '@/lib/assessmentReview.mjs';
import { keyTermsChips, termCountLine } from '@/lib/keyTerms.mjs';
import ClassroomDraftButton from '@/components/integrations/ClassroomDraftButton';
import { stagesFor } from '@/lib/materialView.mjs';
import { LEVELS, fileShownFirst } from '@/lib/makeChoices.mjs';
import ProjectionDeck from '@/components/sheets/ProjectionDeck';
import WorksheetLayout from './WorksheetLayout';
import { canAdjustLayout } from '@/lib/worksheetLayout.mjs';
import VideoWorksheetSource, { VideoAnswerKey } from './VideoWorksheetSource';

// The stored sheet is a fixed-width print document. Fit its printed pages only
// in this screen preview, keeping the document used for printing and scans intact.
function SheetFrame({ title, html, focusNumber }) {
  const ref = useRef(null);
  useEffect(() => {
    const frame = ref.current;
    function fit() {
      const doc = frame.contentDocument;
      const available = doc?.documentElement?.clientWidth;
      if (!available) return;
      const pages = Array.from(doc.querySelectorAll('.page'));
      const paper = Math.max(0, ...pages.map(page => page.offsetWidth));
      if (!paper) return;
      if (!doc.querySelector('style[data-lulia-preview]')) {
        const style = doc.createElement('style');
        style.dataset.luliaPreview = '';
        style.textContent = '@media screen {body {zoom: var(--lulia-preview-scale, 1)}}';
        doc.head.appendChild(style);
      }
      doc.documentElement.style.setProperty('--lulia-preview-scale', String(Math.min(1, available / paper)));
    }
    function focusItem() {
      fit();
      if (!focusNumber) return;
      const doc = frame.contentDocument;
      const marker = Array.from(doc?.querySelectorAll('.question .qnum') || [])
        .find(el => el.textContent.trim() === String(focusNumber));
      const question = marker?.closest('.question');
      if (question) {
        question.style.outline = '2px solid #24827b';
        question.style.outlineOffset = '3px';
        frame.contentWindow.scrollTo(0, question.getBoundingClientRect().top + frame.contentWindow.scrollY - 24);
      }
    }
    frame.addEventListener('load', focusItem);
    const observer = new ResizeObserver(fit);
    observer.observe(frame);
    focusItem();
    return () => {
      observer.disconnect();
      frame.removeEventListener('load', focusItem);
    };
  }, [html, focusNumber]);

  return <iframe key={focusNumber} ref={ref} title={title} srcDoc={html} sandbox="allow-same-origin"
    className="cw-print-preview block w-full bg-white border-0" />;
}

// Suggestion chips under a finished sheet. Each is a plain refine message; a
// chip that switches to a template is hidden while that template is on screen.
// `first` marks the changes that stay in view; the rest open under More changes (Phase 167).
const CHIPS = [
  { text: 'Make it easier', first: true },
  { text: 'Make it harder', first: true },
  { text: 'Add 2 word problems', first: true, template: 'quiz_test' },
  { text: 'Exit ticket version', template: 'exit_ticket' },
  { text: 'Spanish version' },
  { text: 'Turn this into a homework packet', template: 'homework_packet' },
  { text: 'Study guide version', template: 'study_guide' },
  { text: 'Slides to teach this', action: 'slides', template: 'slide_deck', first: true },
  { text: 'Slides students fill in', action: 'student_slides', template: 'student_slides' },
  // Phase 49: only on a sheet whose diagram is a library drawing (GET /assignments/{id} says so).
  { text: 'Label it online', action: 'diagram_activity', needs: 'label_online', first: true },
];
export const REFINE_CHIPS = CHIPS.map((c) => c.text);

export const ACTIVITY_TEMPLATE = 'label_diagram';

// Teaching slides are changed by message (Phase 130): Lulia sends back only the slides it changes.
export const DECK_CHIPS = ['Make it shorter', 'Use simpler words', 'Add a slide with an example', 'Make the questions harder'];

// A teacher guide is written again by its own job when it is changed (Phase 132).
export const GUIDE_CHIPS = ['Make it shorter', 'Use simpler words', 'Use a different example'];

// An online activity is drawn from the library and not edited at all.
function chipsFor(templateId, assignment, delivery) {
  if (templateId === 'teacher_guide') return GUIDE_CHIPS.map((text) => ({ text }));
  if (templateId === 'key_terms') return keyTermsChips(assignment);
  if (templateId === 'slide_deck') return DECK_CHIPS.filter((text) => assignment?.question_count !== 0 || !/questions/.test(text)).map((text) => ({ text }));
  if (templateId === ACTIVITY_TEMPLATE) return [];
  return CHIPS.filter((c) => (!c.template || (c.template !== templateId && c.template !== delivery)) && (!c.needs || assignment?.[c.needs]));
}

/** The chips in view and the ones under More changes. A short list (a deck's, a guide's) is all in view. */
export function splitChips(chips) {
  const lead = chips.some((c) => c.first) ? chips.filter((c) => c.first) : chips;
  return [lead, chips.filter((c) => !lead.includes(c))];
}

// What the pane says under the title: format, version, count, and for a
// packet how many nights it covers (mirrors template_renderer.packet_day_plan).
function artifactMeta(artifact) {
  const bits = [artifact.template_label];
  if (artifact.output_template_id === ACTIVITY_TEMPLATE) {
    if (artifact.question_count) bits.push(`${artifact.question_count} parts`);
    bits.push('online');
    return bits.filter(Boolean).join(' · ');
  }
  if (artifact.version > 1) bits.push(`v${artifact.version}`);
  if (artifact.look === 'ink_saver') bits.push('Ink saver');
  if (artifact.level && artifact.level !== 'on_grade') bits.push(LEVELS.find((l) => l.id === artifact.level)?.label);
  if (artifact.slide_count) bits.push(`${artifact.slide_count} slides`);
  else if (artifact.output_template_id === 'key_terms') bits.push(termCountLine(artifact.term_count));
  else if (artifact.question_count) bits.push(`${artifact.question_count} questions`);
  if (artifact.output_template_id === 'homework_packet' && artifact.question_count) {
    const nights = Math.min(5, artifact.question_count);
    bits.push(`${nights} night${nights === 1 ? '' : 's'}`);
  }
  return bits.filter(Boolean).join(' · ');
}

// What each look is for, under its name in the Change look menu. The looks
// themselves come from the server (sheet_looks.TEACHER_LOOKS) on the artifact.
const LOOK_HINTS = {
  retro_earth: 'The look for this grade',
  illustrated: 'Large type and cut-paper details',
  workbook: 'Structured practice and homework',
  academic: 'Serif type and numbered items',
  full_colour: 'Colour pictures and diagrams',
  ink_saver: 'Black and white, no fills',
};

/**
 * "Change look": the same sheet in another look. No model call, so it is
 * instant and the questions and the key cannot change. Each choice is a
 * Create turn that stores a new version.
 */
function LookChip({ artifact, disabled, onLook, onRememberLook }) {
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState('');
  const remember = async () => {
    setSaving(true);
    setOpen(false);
    try {
      await onRememberLook(artifact.look);
      setFeedback('Saved for this class');
    } catch {
      setFeedback('Couldn’t save. Try again.');
    } finally {
      setSaving(false);
    }
  };
  const [open, setOpen] = useState(false);
  const looks = artifact?.looks || [];
  if (!looks.length || !onLook) return null;
  const current = artifact.look || null;   // null: an older sheet in a theme the chip does not offer, so neither is ticked
  return (
    <span className="relative">
      <button
        type="button"
        disabled={disabled || saving}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="px-2.5 py-1 rounded-full text-[11.5px] font-bold disabled:opacity-50 flex items-center gap-1"
        style={{ background: 'white', border: '1px solid var(--coral)', color: 'var(--coral)' }}
      >
        <Palette className="w-3 h-3" /> Change look
      </button>
      {open && (
        <span
          role="menu"
          className="absolute left-0 bottom-full mb-1.5 z-20 flex flex-col p-1 rounded-xl min-w-[225px] max-h-[55vh] overflow-y-auto"
          style={{ background: 'white', border: '1px solid var(--border)', boxShadow: '0 8px 24px rgba(58,50,44,.16)' }}
        >
          <span className="px-2.5 py-1 text-xs font-bold">Apply just this once</span>
          {looks.map((look) => {
            const on = look.id === current;
            return (
              <button
                key={look.id}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                disabled={on}
                onClick={() => { setOpen(false); onLook(look); }}
                className="flex items-start gap-2 px-2.5 py-2 rounded-lg text-left"
                style={{ background: on ? 'var(--cream)' : 'transparent', cursor: on ? 'default' : 'pointer' }}
              >
                <span className="w-4 pt-0.5 shrink-0">{on && <Check className="w-3.5 h-3.5" style={{ color: 'var(--sage)' }} />}</span>
                <span className="flex flex-col">
                  <span className="text-[12.5px] font-bold" style={{ color: 'var(--text-dark)' }}>{look.label}</span>
                  <span className="text-[11px]" style={{ color: 'var(--text-light)' }}>{LOOK_HINTS[look.id] || ''}</span>
                </span>
              </button>
            );
          })}
          {current && onRememberLook && (
            <button type="button" role="menuitem" disabled={saving} onClick={remember}
              className="text-left border-t px-2.5 py-2 text-xs font-bold text-emerald-900">
              Remember for this class
              <span className="block font-normal">{looks.find(item => item.id === current)?.label}</span>
            </button>
          )}
        </span>
      )}
      <span role="status" className="text-xs">{saving ? 'Saving…' : feedback}</span>
    </span>
  );
}

function StageStrip({ artifact }) {
  const stages = stagesFor(artifact);
  const idx = Math.max(0, stages.findIndex((s) => s.id === artifact?.stage));
  return (
    <ol className="flex flex-col gap-2 w-full max-w-sm">
      {stages.map((s, i) => {
        const done = i < idx;
        const now = i === idx;
        return (
          <li key={s.id} className="flex items-center gap-2.5 text-[13px]" style={{ color: now ? 'var(--text-dark)' : 'var(--text-light)' }}>
            <span
              className="w-5 h-5 rounded-full flex items-center justify-center shrink-0"
              style={{
                background: done ? 'var(--sage)' : now ? 'var(--coral)' : 'var(--cream)',
                border: done || now ? 'none' : '1px solid var(--border)',
                color: 'white',
              }}
            >
              {done ? <Check className="w-3 h-3" /> : now ? <Loader2 className="w-3 h-3 animate-spin" /> : null}
            </span>
            <span className={now ? 'font-bold' : ''}>{s.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

/**
 * The right pane: the sheet the thread is working on. Generating shows the
 * stage, not a spinner; complete shows the stored copy (student / with key)
 * with Print, PDF, Open, Send to class and the refine chips.
 */
export default function ArtifactPane({
  artifact, assignment, classes = [], threadClassId, threadId, onLayoutSave, sending, videoEnabled = false,
  onRefine, onLook, onRememberLook, onSend, onCheckKey, onReport, onCheckStatus, checkingStatus, className = '', style = {},
  googleTarget = null, googleRun = null, onGoogleRan = null, onMakeSlidesForGoogle = null, fileTarget = null,
  classroom, classroomReturnPath,
}) {
  const [tab, setTab] = useState('student');
  const [busy, setBusy] = useState(null);
  const [notice, setNotice] = useState(null);
  const [reporting, setReporting] = useState(false);
  const [reportText, setReportText] = useState('');
  const [reportQ, setReportQ] = useState('');
  const [reportCategory, setReportCategory] = useState('');
  const [printing, setPrinting] = useState(null); // { download } while the Print dialog is open
  const [slidesView, setSlidesView] = useState(null); // student slides as a page: { id, html } or { id, error }
  const [moreChips, setMoreChips] = useState(false);  // the lesser change chips, shown under More changes

  const artifactId = artifact?.assignment_id || null;
  // Slides students fill in (Phase 85, on Create since Phase 130): a sheet that opens on its slides.
  const isStudentSlides = artifact?.delivery === 'student_slides';
  const showSlides = isStudentSlides && artifact?.status === 'complete';
  // A teacher guide (Phase 119, on Create since Phase 132) is one page for the teacher: no student copy and no key.
  const isGuide = artifact?.output_template_id === 'teacher_guide';
  // Key terms (Phase 184): the student copy and the teacher's, which names the standard each word serves. No answer key.
  const isKeyTerms = artifact?.output_template_id === 'key_terms';
  useEffect(() => { setTab(isStudentSlides ? 'slides' : isGuide ? 'teacher' : 'student'); }, [artifactId, isStudentSlides, isGuide]);
  useEffect(() => {
    if (!showSlides || tab !== 'slides' || slidesView?.id === artifactId) return undefined;
    let live = true;
    apiFetch(`/api/v1/assignments/${artifactId}/student-slides/preview`)
      .then((r) => { if (live) setSlidesView({ id: artifactId, html: r.html, count: r.slide_count }); })
      .catch(() => { if (live) setSlidesView({ id: artifactId, error: 'The slides could not be shown. Open them to try again.' }); });
    return () => { live = false; };
  }, [showSlides, tab, artifactId, slidesView?.id]);

  // A fresh key check may put a generated quiz on hold. Stop the print
  // before asking for a PDF when this happens.
  async function checkKeyFirst() {
    const trust = artifact?.trust;
    if (!trust || trust.key_checked || !trust.can_check || !onCheckKey) return null;
    try {
      const t = await onCheckKey(artifact.assignment_id);
      if (t?.release_blocked) {
        setPrinting(null);
        throw new Error('Check the flagged questions before printing.');
      }
      if (t?.key_problems) {
        const text = `${t.key_problems} answer${t.key_problems === 1 ? '' : 's'} may be wrong. Check the key before handing this out.`;
        setNotice(text);
        return text;
      }
    } catch (error) {
      if (artifact.output_template_id === 'quiz_test') throw error;
      const text = 'Lulia could not check the key just now. Printing anyway.';
      setNotice(text);
      return text;
    }
    return null;
  }

  // Every student copy prints for a class, so its scan code can file the stack.
  // A deck is not handed in and prints as it is.
  async function printStudent() {
    if (artifact?.output_template_id === 'slide_deck') {
      await checkKeyFirst();
      return openPdf('student');
    }
    setNotice(null);
    return setPrinting({ download: false });
  }

  async function submitReport() {
    if (!artifact || !reportText.trim() || !onReport) return;
    setBusy('report'); setNotice(null);
    try {
      const r = await onReport(artifact.assignment_id, reportText.trim(), reportQ ? Number(reportQ) : null, reportCategory || null);
      setNotice(r?.message || 'Thanks, filed.');
      setReporting(false); setReportText(''); setReportQ(''); setReportCategory('');
    } catch (e) {
      setNotice(plainError(e, "Lulia couldn't file that report. Try again in a moment."));
    } finally {
      setBusy(null);
    }
  }

  const shell = `rounded-card flex flex-col overflow-hidden ${className}`;
  const shellStyle = { background: 'var(--warm-card)', border: '1px solid var(--border)', ...style };
  const btn = 'flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[12px] font-bold disabled:opacity-50';
  const btnStyle = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' };

  async function openPdf(variant, { download = false } = {}) {
    if (!artifact) return;
    const action = `${variant}${download ? '-dl' : ''}`;
    setBusy(action); setNotice(null);
    try {
      const qs = `variant=${variant}${download ? '&download=1' : ''}`;
      const r = await apiFetch(`/api/v1/assignments/${artifact.assignment_id}/pdf?${qs}`);
      if (r?.pdf_url) window.open(r.pdf_url, '_blank', 'noopener');
      else setNotice('The PDF is not ready for this sheet yet.');
    } catch (e) {
      // A shelf copy has no inline HTML to print from, but it came with its own PDF.
      const shelfPdf = variant === 'student' ? assignment?.file_paths?.pdf_url : null;
      if (shelfPdf) window.open(shelfPdf, '_blank', 'noopener');
      else setNotice(plainError(e, "Lulia couldn't get that PDF ready. Try again in a moment."));
    } finally {
      setBusy(null);
    }
  }

  const isDeck = artifact?.output_template_id === 'slide_deck';
  const wanted = fileShownFirst(fileTarget, artifact);
  // Label the Diagram (Phase 49): a live page, not a sheet. No print, no key
  // tab, no edits; the student link is the thing to hand out.
  const isActivity = artifact?.output_template_id === ACTIVITY_TEMPLATE;
  const activityUrl = assignment?.file_paths?.activity_url || artifact?.activity_url || null;
  const [leadChips, restChips] = splitChips(artifact ? chipsFor(artifact.output_template_id, assignment, artifact.delivery) : []);

  // A guide's pictures for the board, as slides.
  async function guidePictures() {
    setBusy('pptx'); setNotice(null);
    try {
      const r = await apiFetch(`/api/v1/assignments/${artifact.assignment_id}/pptx?variant=teacher&download=1`);
      if (r?.pptx_url) window.location.assign(r.pptx_url);
      else setNotice('That file is not ready yet.');
    } catch (e) {
      setNotice(plainError(e, "Lulia couldn't get that file ready. Try again in a moment."));
    } finally {
      setBusy(null);
    }
  }

  async function copyStudentLink() {
    if (!activityUrl) return;
    try {
      await navigator.clipboard.writeText(activityUrl);
      setNotice('Student link copied. Paste it wherever your class finds its links.');
    } catch {
      setNotice(`Copy this link for students: ${activityUrl}`);
    }
  }

  if (!artifact) {
    return (
      <section className={shell} style={shellStyle}>
        <div className="flex-1 flex flex-col items-center justify-center text-center p-8">
          <div className="w-14 h-14 rounded-2xl flex items-center justify-center mb-3" style={{ background: 'var(--cream)' }}>
            <FileText className="w-7 h-7" style={{ color: 'var(--teal)' }} />
          </div>
          <h3 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>What you create appears here</h3>
          <p className="text-[13px] mt-1 max-w-xs" style={{ color: 'var(--text-mid)' }}>
            Say what you are teaching. What you create shows here, with a checked answer key.
          </p>
        </div>
      </section>
    );
  }

  if (artifact.status === 'unavailable') {
    return (
      <section className={shell} style={shellStyle}>
        <div className="flex flex-col items-start gap-3 p-6" role="status">
          <h3 className="font-serif text-[18px]">Material unavailable</h3>
          <p className="text-[13px]">{artifact.error}</p>
        </div>
      </section>
    );
  }

  if (artifact.status === 'generating' && generationDelayed(artifact)) {
    return (
      <section className={shell} style={shellStyle}>
        <div className="flex flex-col items-start gap-3 p-6">
          <h3 className="font-serif text-[18px]">Taking longer than usual</h3>
          <p className="text-[13px]">This has taken five minutes or longer. Lulia is still checking for a finished copy.</p>
          {artifact.stage_label && <p className="text-[12px]">Last reported step · {artifact.stage_label}</p>}
          {onCheckStatus && <button type="button" className="cw-button" onClick={onCheckStatus} disabled={checkingStatus}>
            {checkingStatus ? 'Checking…' : 'Check status now'}
          </button>}
        </div>
      </section>
    );
  }

  if (artifact.status === 'generating') {
    return (
      <section className={shell} style={shellStyle}>
        <div className="flex-1 flex flex-col items-center justify-center p-8 gap-5">
          <h3 className="font-serif text-[18px] text-center" style={{ color: 'var(--text-dark)' }}>
            Making your {artifact.template_label?.toLowerCase() || 'sheet'}
          </h3>
          <StageStrip artifact={artifact} />
          <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>You can keep working in this conversation while Lulia prepares your material.</p>
        </div>
      </section>
    );
  }

  if (artifact.status === 'failed') {
    return (
      <section className={shell} style={shellStyle}>
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center gap-2">
          <AlertCircle className="w-7 h-7" style={{ color: 'var(--coral)' }} />
          <h3 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>That one did not come out</h3>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{artifact.error || 'Generation failed.'} Ask me to make it again.</p>
        </div>
      </section>
    );
  }

  const slides = slidesView?.id === artifactId ? slidesView : null;
  const html = tab === 'teacher' ? (assignment?.answer_key_html || '')
    : tab === 'slides' ? (slides?.html || '') : (assignment?.student_html || '');
  const lookAt = artifact.trust?.check_these || [];
  const review = assessmentReview(assignment || artifact);
  // Do not mount GoogleButtons with a queued save until the complete review has arrived.
  const blocked = review.blocked || (review.isAssessment && !assignment);
  const trusted = artifact.trust?.key_checked && !review.needsReview;
  const toggle = (active) => `px-2.5 py-1.5 text-[12px] font-bold flex items-center gap-1 ${active ? 'text-white' : ''}`;

  return (
    <section className={shell} style={shellStyle}>
      {!blocked && printing && (
        <PrintDialog
          assignmentId={artifact.assignment_id}
          title={artifact.title}
          defaultClassId={threadClassId}
          download={printing.download}
          beforePrint={checkKeyFirst}
          onClose={() => setPrinting(null)}
        />
      )}
      <div className="min-w-0 px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
        <div className="min-w-0 [overflow-wrap:anywhere]">
          <h3 className="font-serif text-[16px]" style={{ color: 'var(--text-dark)' }}>{artifact.title}</h3>
          <p className="text-[11px]" style={{ color: 'var(--text-light)' }}>{artifactMeta(artifact)}</p>
          <VideoWorksheetSource video={assignment?.work_order?.browser_material?.video} printable={!isDeck} />
          {review.isAssessment && assignment && (
            <div className="max-h-[36vh] overflow-y-auto">
              <AssessmentReview key={artifactId} assignment={assignment} review={review} disabled={sending || !!busy || !!printing} onCheckKey={onCheckKey} />
            </div>
          )}
          {!review.isAssessment && artifact.trust?.label && (
            <p className="text-[11px] flex items-center gap-1" style={{ color: trusted ? 'var(--sage)' : review.needsReview ? 'var(--coral)' : 'var(--text-light)' }}>
              {trusted ? <ShieldCheck className="w-3 h-3" /> : <AlertCircle className="w-3 h-3" />}
              {artifact.trust.label}
            </p>
          )}
          {!review.isAssessment && lookAt.length > 0 && (
            <ul className="mt-1 text-[11.5px] list-disc pl-4" style={{ color: 'var(--text-mid)' }}>
              {lookAt.map((c) => <li key={`${c.slide}-${c.what}`}>{c.slide ? `Slide ${c.slide}: ` : ''}{c.what}</li>)}
            </ul>
          )}
        </div>
        <div className="cw-artifact-actions mt-2 flex flex-wrap items-center gap-2">
          {isActivity ? (
            <>
              <button type="button" disabled={!activityUrl} onClick={copyStudentLink} className={`action-primary ${btn}`} style={{ border: 'none' }}>
                <Copy className="w-3.5 h-3.5" /> Copy student link
              </button>
              {activityUrl && (
                <a href={activityUrl} target="_blank" rel="noopener noreferrer" className={btn} style={btnStyle}>
                  <ExternalLink className="w-3.5 h-3.5" /> Open
                </a>
              )}
            </>
          ) : isGuide ? (
            <>
              <button type="button" disabled={!!busy} onClick={() => openPdf('teacher')} className={btn} style={btnStyle}>
                {busy === 'teacher' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Printer className="w-3.5 h-3.5" />} Print
              </button>
              <button type="button" disabled={!!busy} onClick={() => openPdf('teacher', { download: true })} className={`${wanted === 'pdf' ? 'action-primary ' : ''}${btn}`} style={wanted === 'pdf' ? { border: 'none' } : btnStyle}>
                {busy === 'teacher-dl' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileDown className="w-3.5 h-3.5" />} PDF
              </button>
              <button type="button" disabled={!!busy} onClick={guidePictures} className={`${wanted === 'pptx' ? 'action-primary ' : ''}${btn}`} style={wanted === 'pptx' ? { border: 'none' } : btnStyle}>
                {busy === 'pptx' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ExportIcon product="pptx" onColor={wanted === 'pptx'} />} Board pictures (PowerPoint)
              </button>
              <Link href={`/assignments/${artifact.assignment_id}`} className={btn} style={btnStyle}>
                <ExternalLink className="w-3.5 h-3.5" /> Open and show on the board
              </Link>
            </>
          ) : (<>
          <div className="flex rounded-lg overflow-hidden" style={{ border: '1px solid var(--border)' }}>
            {isStudentSlides && (
              <button type="button" onClick={() => setTab('slides')} className={toggle(tab === 'slides')} style={{ background: tab === 'slides' ? 'var(--teal)' : 'var(--cream)', color: tab === 'slides' ? 'white' : 'var(--text-dark)' }}>Slides</button>
            )}
            <button type="button" onClick={() => setTab('student')} className={toggle(tab === 'student')} style={{ background: tab === 'student' ? 'var(--teal)' : 'var(--cream)', color: tab === 'student' ? 'white' : 'var(--text-dark)' }}>{isStudentSlides ? 'As a sheet' : 'Student'}</button>
            <button type="button" onClick={() => setTab('teacher')} className={toggle(tab === 'teacher')} style={{ background: tab === 'teacher' ? 'var(--teal)' : 'var(--cream)', color: tab === 'teacher' ? 'white' : 'var(--text-dark)' }}>
              <KeyRound className="w-3.5 h-3.5" /> {isDeck ? 'Teacher notes' : isKeyTerms ? 'Teacher copy' : 'With key'}
            </button>
          </div>
          {tab !== 'slides' && <button type="button" disabled={blocked || !!busy} onClick={printStudent} className={btn} style={btnStyle}>
            {busy === 'student' || busy === 'checking' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Printer className="w-3.5 h-3.5" />}
            {busy === 'checking' ? 'Checking the key…' : 'Print'}
          </button>}
          {tab !== 'slides' && <button type="button" disabled={(blocked && tab !== 'teacher') || !!busy} onClick={() => (tab === 'student' && !isDeck ? setPrinting({ download: true }) : openPdf(tab, { download: true }))} className={`${wanted === 'pdf' ? 'action-primary ' : ''}${btn}`} style={wanted === 'pdf' ? { border: 'none' } : btnStyle}>
            {busy === `${tab}-dl` ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileDown className="w-3.5 h-3.5" />} {tab === 'teacher' ? (isKeyTerms ? 'Teacher PDF' : isDeck ? 'PDF with notes' : 'PDF with key') : 'Student PDF'}
          </button>}
          {!blocked && <ExportMenu review={assignment?.export_review} qtiPilot={assignment?.qti_pilot === true && artifact.output_template_id === 'quiz_test'}
            moodlePilot={assignment?.moodle_pilot === true && artifact.output_template_id === 'quiz_test'} assignmentId={artifact.assignment_id} isDeck={isDeck} variant={tab === 'teacher' ? 'teacher' : 'student'}
            studentSlidesOnly={tab === 'slides'} wanted={wanted} keyTerms={isKeyTerms}
            label={isDeck ? 'Export teaching slides' : tab === 'slides' ? 'Export student slides'
              : isKeyTerms ? 'Export key terms' : review.isAssessment ? 'Export assessment' : 'Export worksheet'}
            className={btn} style={btnStyle} />}
          <Link href={`/assignments/${artifact.assignment_id}`} className={btn} style={btnStyle}>
            <ExternalLink className="w-3.5 h-3.5" /> Open
          </Link>
          {!blocked && showSlides && (
            <ClassroomDraftButton key={artifactId} assignmentId={artifactId} title={artifact.title}
              preferredClassId={artifact.used_class_ids?.includes(threadClassId) ? threadClassId : undefined}
              classroom={classroom} returnPath={classroomReturnPath} label="Send to Google Classroom"
              className={btn} style={btnStyle} disabled={sending} />
          )}
          </>)}
        </div>
        {/* A fixed shelf copy has no stored questions to send to Google. */}
        {!blocked && !isActivity && artifact.editable !== false && (
          <GoogleButtons review={assignment?.export_review} assignmentId={artifact.assignment_id}
            templateId={isStudentSlides ? 'student_slides' : artifact.output_template_id}
            highlight={googleTarget} run={googleRun} onRan={onGoogleRan} disabled={sending} className="mt-2" label="Save to"
            onMakeSlides={!isDeck && !isGuide && !isStudentSlides && onMakeSlidesForGoogle ? onMakeSlidesForGoogle : null} />
        )}
      </div>

      {notice && (
        <div className="px-3 py-1.5 text-[12px]" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>{notice}</div>
      )}

      <div className="flex-1 min-h-[320px] bg-white">
        {isActivity ? (
          activityUrl ? (
            // The live page students get. Trying it here posts a result like a student's would.
            <iframe
              key={activityUrl}
              title={`${artifact.title} (online activity)`}
              src={activityUrl}
              sandbox="allow-scripts allow-same-origin allow-forms"
              className="w-full h-full bg-white"
              style={{ border: 0, minHeight: 320 }}
            />
          ) : (
            <div className="h-full flex items-center justify-center gap-2 text-[13px]" style={{ color: 'var(--text-light)' }}>
              {assignment ? 'The activity page is not ready.' : <><Loader2 className="w-4 h-4 animate-spin" /> Loading the activity…</>}
            </div>
          )
        ) : assignment ? (
          <VideoAnswerKey rows={tab === 'teacher' && assignment.video_answer_sources}>
          {html && isDeck && tab === 'student' ? (
            <ProjectionDeck key={artifact.assignment_id} title={artifact.title} html={html} notesHtml={assignment.answer_key_html} />
          ) : html ? (
            <SheetFrame title={`${artifact.title} (${tab === 'teacher' ? 'answer key' : 'student'})`} html={html} />
          ) : tab === 'slides' ? (
            <div className="h-full min-h-[320px] flex items-center justify-center gap-2 text-[13px] text-center px-6" style={{ color: 'var(--text-light)' }}>
              {slides?.error || <><Loader2 className="w-4 h-4 animate-spin" /> Loading the slides…</>}
            </div>
          ) : tab === 'student' && assignment?.file_paths?.asset_url ? (
            // A shelf copy keeps its designed HTML as a file, not inline (Phase 4).
            <iframe
              title={`${artifact.title} (student)`}
              src={assignment.file_paths.asset_url}
              className="w-full h-full bg-white"
              style={{ border: 0, minHeight: 320 }}
            />
          ) : (
            <div className="h-full flex items-center justify-center text-[13px] text-center px-6" style={{ color: 'var(--text-light)' }}>
              {tab === 'teacher' && assignment?.file_paths?.source === 'worksheet_library'
                ? 'The teacher copy of a shelf sheet opens from the Open page.'
                : 'No rendered copy for this view.'}
            </div>
          )}
          </VideoAnswerKey>
        ) : (
          <div className="h-full flex items-center justify-center gap-2 text-[13px]" style={{ color: 'var(--text-light)' }}>
            <Loader2 className="w-4 h-4 animate-spin" /> Loading the sheet…
          </div>
        )}
      </div>

      <div className="px-3 py-2.5 flex flex-col gap-2" style={{ borderTop: '1px solid var(--border)' }}>
        <div className="flex flex-wrap items-center gap-1.5">
          <Sparkles className="w-3.5 h-3.5" style={{ color: 'var(--coral)' }} />
          {videoEnabled && isDeck && assignment?.work_order?.browser_material?.video ? (
            <span className="text-xs" style={{ color: 'var(--text-mid)' }}>
              Slides made from a video can’t be changed by message.
            </span>
          ) : isActivity ? (
            <span className="text-[11.5px]" style={{ color: 'var(--text-light)' }}>
              Built from Lulia&apos;s drawing library; nothing is generated. For other parts, ask for a new one and list them.
            </span>
          ) : [...leadChips, ...(moreChips ? restChips : [])].map((chip) => (
            <button
              key={chip.text}
              type="button"
              disabled={sending}
              onClick={() => onRefine(chip.text, chip.action)}
              className="px-2.5 py-1 rounded-full text-[11.5px] font-bold disabled:opacity-50"
              style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}
            >
              {chip.text}
            </button>
          ))}
          {!blocked && tab === 'student' && threadId && onLayoutSave && canAdjustLayout(assignment, threadClassId) && (
            <WorksheetLayout key={artifactId} assignment={assignment} Frame={SheetFrame}
              endpoint={'/api/v1/create/threads/' + threadId + '/worksheet-layout/' + artifactId}
              disabled={sending || !!busy || !!printing} onSave={onLayoutSave} />
          )}
          {!isDeck && !isGuide && !isActivity && <LookChip key={artifact.assignment_id} onRememberLook={onRememberLook} artifact={artifact} disabled={sending} onLook={onLook} />}
          {!isActivity && restChips.length > 0 && (
            <button type="button" aria-expanded={moreChips} onClick={() => setMoreChips((open) => !open)}
              className="px-2.5 py-1 rounded-full text-[11.5px] font-bold underline underline-offset-2"
              style={{ background: 'none', border: 'none', color: 'var(--coral)' }}>
              {moreChips ? 'Fewer changes' : `More changes (${restChips.length})`}
            </button>
          )}
          {assignment?.can_refresh_fraction_layout && onLook && (
            <button type="button" disabled={sending}
              onClick={() => onLook({ id: 'fraction_layout', label: 'Refresh fraction layout' })}
              className="px-2.5 py-1 rounded-full border border-[var(--border)] text-[11.5px] font-bold disabled:opacity-50">
              Refresh fraction layout
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {!blocked && artifact.class_id && (
            <span className="flex items-center gap-1 text-[12px]" style={{ color: 'var(--sage)' }}>
              <Check className="w-3.5 h-3.5" /> On {classes.find(c => c.class_id === artifact.class_id)?.name || 'your class'}
            </span>
          )}
          {!blocked && <UseInClass key={artifact.assignment_id} material={artifact} preferredClassId={threadClassId} disabled={sending} onSend={onSend} />}
          <button
            type="button"
            onClick={() => setReporting((v) => !v)}
            aria-expanded={reporting}
            className="ml-auto md:mr-28 flex min-h-8 items-center gap-1 text-[12px] font-bold"
            style={{ color: 'var(--text-mid)' }}
          >
            <Flag className="w-3 h-3" /> Report a problem
          </button>
        </div>
        {reporting && (
          <form
            onSubmit={(e) => { e.preventDefault(); submitReport(); }}
            className="flex flex-col gap-2 p-2.5 rounded-lg"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}
          >
            {(assignment?.content_json?.sources?.length > 0 || assignment?.content_json?.passage) &&
              <label>What needs correcting? <select value={reportCategory} onChange={e => setReportCategory(e.target.value)}>
                <option value="">Other problem</option><option value="source_reference">Source or citation</option>
                <option value="export_omission">Reading missing from an export</option><option value="key_correction">Answer key</option>
                <option value="layout_correction">Page or slide layout</option>
              </select></label>}
            <textarea
              value={reportText}
              onChange={(e) => setReportText(e.target.value)}
              rows={2}
              placeholder="What is wrong? A wrong answer, an unclear question, something off for the grade…"
              className="w-full rounded-lg px-2.5 py-1.5 text-[12.5px]"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
            />
            <div className="flex items-center gap-2">
              <input
                value={reportQ}
                onChange={(e) => setReportQ(e.target.value.replace(/[^0-9]/g, ''))}
                placeholder="Question #"
                className="w-24 rounded-lg px-2 py-1.5 text-[12px]"
                style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
              />
              <button type="submit" disabled={!!busy || !reportText.trim()} className={`action-primary ${btn}`} style={{ border: 'none' }}>
                {busy === 'report' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Flag className="w-3.5 h-3.5" />} Send report
              </button>
              <button type="button" onClick={() => setReporting(false)} className="text-[12px]" style={{ color: 'var(--text-light)' }}>Cancel</button>
            </div>
          </form>
        )}
      </div>
    </section>
  );
}
