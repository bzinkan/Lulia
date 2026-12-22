'use client';

import CompactHomework from '@/components/CompactHomework';
import ClassroomDraftButton, { useClassroomDraftAvailability } from '@/components/integrations/ClassroomDraftButton';
import { useAuth } from '@/components/AuthContext';
import { studioMaterialLabel } from '@/lib/studio.mjs';
import { kindOf } from '@/lib/materialKinds.mjs';
import { useClassContext, useItemClass, useLeaveGuard } from '@/components/ClassContext';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import {
  ArrowLeft, Download, BookOpen, CheckCircle, AlertCircle, Printer, KeyRound, FileDown, Loader2, Pencil, Sparkles,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { backLink, isStudentSlides, shownTopic } from '@/lib/materialView.mjs';
import UseInClass from '@/components/UseInClass';
import PrintDialog from '@/components/PrintDialog';
import OwnSheetEditor from '@/components/ownSheets/OwnSheetEditor';
import ClickableSheet from '@/components/sheets/ClickableSheet';
import VisualEditor from '@/components/sheets/VisualEditor';
import { offerAnswerSpace, RememberAnswerSpace } from '@/components/ClassAnswerSpace';
import { canEditVisuals } from '@/lib/worksheetVisuals.mjs';
import ProjectionDeck from '@/components/sheets/ProjectionDeck';
import EditableSlides from '@/components/sheets/EditableSlides';
import SheetEditor from '@/components/sheets/SheetEditor';
import { changeCount, slidePayload, stripMarks } from '@/lib/slideEdit.mjs';
import GuideView from '@/components/sheets/GuideView';
import ExportMenu from '@/components/exports/ExportMenu';
import GoogleButtons from '@/components/exports/GoogleButtons';
import VideoWorksheetSource, { VideoAnswerKey } from '@/components/create/VideoWorksheetSource';
import { keyTermsChips } from '@/lib/keyTerms.mjs';
import { assessmentLabel } from '@/lib/assessmentPlan.mjs';
import { assessmentReview, applyKeyCheck } from '@/lib/assessmentReview.mjs';
import AssessmentReview from '@/components/create/AssessmentReview';

// One-tap refines. Each is a plain message to POST /assignments/{id}/refine;
// the backend reads the intent (template switch, accommodation, count) itself.
const REFINE_CHIPS = [
  'Make it easier',
  'Make it harder',
  'Add a word bank',
  'Add a worked example',
  'Add 2 more questions',
  'Exit ticket version',
  'Spanish version',
  'ELL version',
  'Turn this into a homework packet',
];

// Teaching slides change the same way (Phase 130): Lulia sends back only the slides it changes.
const DECK_REFINE_CHIPS = ['Make it shorter', 'Use simpler words', 'Add a slide with an example', 'Make the questions harder'];

const REFINE_NOTICE_KEY = (id) => `lulia.refine.notice.${id}`;

/**
 * Assignment detail (Phases 0-1 of docs/CHAT_FIRST_PLAN.md): previews the stored
 * HTML (student view or with the answer key), prints and downloads real PDFs via
 * GET /assignments/{id}/pdf, refines the sheet by message (a new version, the
 * original kept), and keeps the question table for a quick scan.
 */
export default function AssignmentDetail() {
  const params = useParams();
  const router = useRouter();
  const [assignment, setAssignment] = useState(null);
  const [loading, setLoading] = useState(true);
  const classroom = useClassroomDraftAvailability();
  const { teacher } = useAuth();
  const [tab, setTab] = useState('student');
  const [studentSlidesRequested, setStudentSlidesRequested] = useState(false);
  const [back, setBack] = useState(() => backLink(''));
  useEffect(() => {
    setStudentSlidesRequested(new URLSearchParams(window.location.search).get('export') === 'student-slides');
    setBack(backLink(window.location.search));
  }, [params.id]);
  // Student slides open on the slides themselves, drawn as students will see them (Phase 105).
  const [slidesPreview, setSlidesPreview] = useState(null);   // { html } | { error } while open
  const slidesMaterial = isStudentSlides(assignment);
  const template = assignment?.output_template_id;
  const templateName = template?.replace(/_/g, ' ');
  const review = assessmentReview(assignment);
  const { blocked } = review;
  const materialLabel = review.plan ? assessmentLabel(review.plan.purpose) : teacher?.workspace_environment === 'high_school'
    ? studioMaterialLabel(kindOf(template, null, assignment?.work_order?.job), templateName, template)
    : templateName;
  useEffect(() => {
    if (String(assignment?.assignment_id) !== String(params.id) || assignment?.status !== 'complete') return;
    const url = new URL(window.location.href);
    if (url.searchParams.get('view') === 'teacher' && url.searchParams.get('from') === 'next-week') {
      // One explicit teacher action. A reload or a copied link reopens the student view.
      url.searchParams.delete('view');
      window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash);
      setTab('teacher');
    } else if (slidesMaterial) setTab('slides');
  }, [slidesMaterial, assignment?.status, assignment?.assignment_id, params.id]);
  // A sheet the teacher may edit opens its slides with every word that is theirs marked, to type over (Phase 186).
  const slidesEditable = !!assignment?.editor?.can_edit;
  const slidesQuery = slidesEditable ? '?editable=1' : '';
  const asPreview = (r) => ({ html: r.html, count: r.slide_count, texts: r.texts || null });
  useEffect(() => {
    if (tab !== 'slides' || slidesPreview || !assignment) return undefined;
    let live = true;
    apiFetch(`/api/v1/assignments/${params.id}/student-slides/preview${slidesQuery}`)
      .then((r) => { if (live) setSlidesPreview(asPreview(r)); })
      .catch(() => { if (live) setSlidesPreview({ error: 'The slides could not be shown. Reload the page to try again.' }); });
    return () => { live = false; };
  }, [tab, slidesPreview, params.id, assignment, slidesQuery]);
  // Words typed on the slides, by the preview's keys, until they are saved as a new version or undone.
  const [slideEdits, setSlideEdits] = useState({});
  const [slidesFrame, setSlidesFrame] = useState(0);       // a new number draws the slides again, as stored
  const [savingSlides, setSavingSlides] = useState(false);
  const [slideError, setSlideError] = useState(null);
  const slideChanges = changeCount(slidesPreview?.texts, slideEdits);
  const wordsPending = slideChanges > 0;
  useLeaveGuard(wordsPending, () => window.confirm('Leave without saving the words you changed on the slides?'));
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [notice, setNotice] = useState(null);
  // A sheet opens in its own class. One opened from a class folder stays in that class: it may be printed for two.
  const { activeClassId } = useClassContext();
  const printClassId = back.classId || (assignment?.used_class_ids?.includes(activeClassId) ? activeClassId : assignment?.class_id);
  useItemClass(printClassId);
  // A new version that is ready after the teacher went to another class or page must not pull them back to it.
  const onPage = useRef(true);
  useEffect(() => { onPage.current = true; return () => { onPage.current = false; }; }, []);
  const [refineText, setRefineText] = useState('');
  const [refining, setRefining] = useState(false);
  const [refineNote, setRefineNote] = useState(null);
  const [printing, setPrinting] = useState(null); // { download } while the Print dialog is open
  const [editing, setEditing] = useState(null); // { part } while the sheet is being edited by hand (Phase 112)
  // A teacher's own worksheet (Phase 103): its page is the uploaded PDF, so this page shows the
  // key and the name box to check instead of a rendered copy.
  const [own, setOwn] = useState(null);
  const ownSheet = assignment?.output_template_id === 'own_sheet';
  useEffect(() => {
    if (!ownSheet) return undefined;
    let live = true;
    apiFetch(`/api/v1/own-sheets/${params.id}`).then((r) => { if (live) setOwn(r); })
      .catch(() => { if (live) setOwn({ failed: true }); });
    return () => { live = false; };
  }, [ownSheet, params.id]);

  useEffect(() => {
    let live = true;
    let timer;
    async function load() {
      try {
        const data = await apiFetch(`/api/v1/assignments/${params.id}`);
        if (!live) return;
        setAssignment(data);
        if (data.status === 'generating') timer = setTimeout(load, 3500);
      } catch (e) {
        if (live) setError(plainError(e, "Lulia couldn't open this sheet. Try again in a moment."));
      } finally {
        if (live) setLoading(false);
      }
    }
    setLoading(true);
    setTab('student');
    setSlidesPreview(null);
    setError(null);
    if (params.id) load();
    // A refine navigates here with its summary stashed for one read.
    try {
      const stashed = window.sessionStorage.getItem(REFINE_NOTICE_KEY(params.id));
      if (stashed) {
        setNotice(stashed);
        window.sessionStorage.removeItem(REFINE_NOTICE_KEY(params.id));
      }
    } catch { /* storage unavailable */ }
    return () => { live = false; clearTimeout(timer); };
  }, [params.id]);

  async function checkKey(id) {
    const response = await apiFetch(`/api/v1/assignments/${id}/check-key`, { method: 'POST' });
    setAssignment(current => applyKeyCheck(current, id, response));
  }

  const reload = useCallback(() => {
    apiFetch(`/api/v1/assignments/${params.id}`).then(setAssignment).catch(() => {});
  }, [params.id]);

  // Refine = patch the stored content JSON and re-render as a NEW version. The
  // backend runs the deterministic checks and the answer-key check; when it
  // cannot make the change cleanly it returns applied:false and nothing changes.
  async function refine(message, refreshFractionLayout = false) {
    const text = (message || '').trim();
    if (!text || refining) return;
    setRefining(true); setRefineNote(null);
    try {
      const r = await apiFetch(`/api/v1/assignments/${params.id}/refine`, {
        method: 'POST',
        body: JSON.stringify({ message: text, refresh_fraction_layout: refreshFractionLayout }),
      });
      if (r?.applied && r.assignment_id) {
        openVersion(r);
      } else {
        setRefineNote(r?.note || 'That change could not be made cleanly, so the sheet is unchanged.');
      }
    } catch (e) {
      setRefineNote(plainError(e, "Lulia couldn't make that change, so the sheet is as it was. Try again in a moment."));
    } finally {
      setRefining(false);
    }
  }

  // Words typed on the slides are saved like an edit in the panel: a new version, the one before kept (Phase 186).
  async function saveSlideWords() {
    if (savingSlides || !slideChanges || !assignment?.editor) return;
    setSavingSlides(true); setSlideError(null);
    try {
      const r = await apiFetch(`/api/v1/assignments/${params.id}/edit`, {
        method: 'POST', body: JSON.stringify(slidePayload(assignment.editor, slidesPreview?.texts, slideEdits)),
      });
      if (r?.applied && r.assignment_id) {
        setSlideEdits({});
        openVersion(r);
        return;
      }
      setSlideError(r?.note || 'That could not be saved. Nothing has changed.');
    } catch (e) {
      setSlideError(plainError(e, "Lulia couldn't save that. Nothing has changed. Try again in a moment."));
    }
    setSavingSlides(false);
  }

  function undoSlideWords() {
    setSlideEdits({});
    setSlideError(null);
    setSlidesFrame((n) => n + 1);
  }

  // A new version of this sheet opens where the teacher was, with what changed at the top.
  function openVersion(r) {
    if (!onPage.current) return;
    try {
      window.sessionStorage.setItem(REFINE_NOTICE_KEY(r.assignment_id), `v${r.version}: ${r.summary}`);
    } catch { /* storage unavailable */ }
    router.push(`/assignments/${r.assignment_id}${back.search}`);
  }

  function downloadHtml(html, filename) {
    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  // The PDF endpoint renders on first request (Playwright, server side) and
  // caches by version, so the second click is instant.
  async function openPdf(variant, { download = false } = {}) {
    const action = `${variant}${download ? '-download' : ''}`;
    setBusy(action); setNotice(null);
    try {
      const qs = `variant=${variant}${download ? '&download=1' : ''}`;
      const r = await apiFetch(`/api/v1/assignments/${params.id}/pdf?${qs}`);
      if (r?.pdf_url) window.open(r.pdf_url, '_blank', 'noopener');
      else setNotice('The PDF is not available for this assignment yet.');
    } catch (e) {
      setNotice(plainError(e, "Lulia couldn't get that PDF ready. Try again in a moment."));
    } finally {
      setBusy(null);
    }
  }

  if (loading) {
    return (
      <div className="animate-pulse space-y-4">
        <div className="h-8 bg-gray-200 rounded w-1/3"></div>
        <div className="h-4 bg-gray-200 rounded w-1/2"></div>
        <div className="h-96 bg-gray-200 rounded-xl"></div>
      </div>
    );
  }

  if (error || !assignment) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
        <AlertCircle className="w-8 h-8 text-red-400 mx-auto mb-2" />
        <p className="text-red-700">{error || 'Assignment not found'}</p>
        <Link href="/calendar" className="text-indigo-600 hover:text-indigo-700 text-sm mt-2 inline-block">
          Back to Calendar
        </Link>
      </div>
    );
  }

  // A teacher guide has its own page: no student copy, no questions (Phase 119).
  if (assignment.output_template_id === 'teacher_guide') {
    return <GuideView key={assignment.assignment_id} assignment={assignment} back={back} onReload={reload} />;
  }

  const questions = assignment.questions || [];
  const qaReport = assignment.qa_report || {};
  const studentHtml = assignment.student_html || '';
  const keyHtml = assignment.answer_key_html || '';
  const qaOkay = qaReport.approved && !review.needsReview && !qaReport.edit?.changed?.length && !qaReport.edit?.added?.length;
  const canEdit = !!assignment.editor?.can_edit;
  const showingSlides = tab === 'slides';
  const html = tab === 'teacher' ? keyHtml : showingSlides ? (slidesPreview?.html || '') : studentHtml;
  const typingOnSlides = !!(showingSlides && canEdit && !editing && !refining && slidesPreview?.texts);
  const generating = assignment.status === 'generating';
  const failed = assignment.status === 'failed';
  const topic = shownTopic(assignment.work_order?.topic);
  const safeTitle = (assignment.title || 'assignment').replace(/[\\/:*?"<>|]+/g, ' ').trim();
  const isDeck = assignment.output_template_id === 'slide_deck';
  // Key terms (Phase 184): a student copy and a teacher copy, no answer key; changed by message like a sheet.
  const isKeyTerms = assignment.output_template_id === 'key_terms';
  const slideCount = assignment.content_json?.deck?.slide_count;
  // A shelf copy keeps its student page as a stored file instead of inline HTML.
  const hasStudentCopy = !!(studentHtml || assignment.file_paths?.pdf_url || assignment.file_paths?.asset_url
    || (ownSheet && own?.ready));
  // Every student copy prints for a class; a deck is not handed in and prints as it is.
  const printStudent = (options = {}) => (isDeck ? openPdf('student', options) : setPrinting({ download: !!options.download }));

  const btn = 'bg-white hover:bg-gray-50 text-gray-700 border border-gray-300 px-3 py-2 rounded-lg font-medium text-sm transition-colors flex items-center gap-2 disabled:opacity-50';
  const toggle = (active) => `px-3 py-1.5 text-sm font-medium flex items-center gap-1 ${active ? 'bg-indigo-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`;

  return (
    <div>
      {!blocked && printing && (
        <PrintDialog
          assignmentId={params.id}
          title={assignment.title}
          defaultClassId={printClassId}
          download={printing.download}
          onClose={() => setPrinting(null)}
        />
      )}
      <Link href={back.href} className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 mb-4">
        <ArrowLeft className="w-4 h-4" />
        {back.label}
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">{assignment.title}</h1>
          <div className="flex flex-wrap items-center gap-3 mt-2 text-sm text-gray-500">
            <span className="capitalize">{slidesMaterial ? 'Student slides' : materialLabel}</span>
            <span>·</span>
            <span>{isDeck && slideCount ? `${slideCount} slides` : `${questions.length} question${questions.length === 1 ? '' : 's'}`}</span>
            <span>·</span>
            <span>{new Date(assignment.created_at).toLocaleDateString()}</span>
            {assignment.version > 1 && (<><span>·</span><span>v{assignment.version}</span></>)}
            {assignment.source_assignment_id && (
              <>
                <span>·</span>
                <Link href={`/assignments/${assignment.source_assignment_id}${back.search}`} className="text-indigo-600 hover:text-indigo-700">
                  {assignment.version > 1 ? 'Refined from the previous version' : 'Based on another sheet'}
                </Link>
              </>
            )}
          </div>
          {topic && <p className="text-sm text-gray-600 mt-1">Topic: {topic}</p>}
          {isDeck && assignment.status === 'complete' && assignment.trust?.label && (
            <div className="text-sm text-gray-600 mt-1">
              {assignment.trust.label}
              {assignment.trust.check_these?.length > 0 && (
                <ul className="list-disc pl-5 mt-1">
                  {assignment.trust.check_these.map((c) => <li key={`${c.slide}-${c.what}`}>{c.slide ? `Slide ${c.slide}: ` : ''}{c.what}</li>)}
                </ul>
              )}
            </div>
          )}
          <VideoWorksheetSource video={assignment.work_order?.browser_material?.video} printable={!isDeck && !generating && !failed} />
        </div>
        <div className="flex flex-wrap gap-2">
          {!blocked && <UseInClass key={assignment.assignment_id} material={assignment} />}
          {!ownSheet && <div className="flex rounded-lg overflow-hidden border border-gray-300">
            {slidesMaterial && assignment.status === 'complete' && (
              <button type="button" onClick={() => setTab('slides')} className={toggle(showingSlides)}>
                <BookOpen className="w-3.5 h-3.5" /> Slides
              </button>
            )}
            <button type="button" onClick={() => setTab('student')} className={toggle(tab === 'student')}>
              {slidesMaterial ? 'As a sheet' : 'Student view'}
            </button>
            <button type="button" onClick={() => setTab('teacher')} className={toggle(tab === 'teacher')}>
              <KeyRound className="w-3.5 h-3.5" /> {isDeck ? 'Teacher notes' : isKeyTerms ? 'Teacher copy' : 'With key'}
            </button>
          </div>}
          {canEdit && (
            <button type="button" disabled={!!editing || refining || wordsPending} onClick={() => setEditing({ part: null })} className={btn}
              title={wordsPending ? 'Save or undo the words you changed on the slides first.' : undefined}>
              <Pencil className="w-4 h-4" /> Edit
            </button>
          )}
          {!blocked && !ownSheet && assignment.status === 'complete' && assignment.teacher_id === teacher?.teacher_id && (
            <ClassroomDraftButton assignmentId={assignment.assignment_id}
              preferredClassId={assignment.used_class_ids?.includes(printClassId) ? printClassId : undefined} classroom={classroom} title={assignment.title} />
          )}
          {!blocked && !ownSheet && !showingSlides && tab === 'student' && canEditVisuals(assignment, printClassId)
            && assignment.teacher_id === teacher?.teacher_id && (
            <VisualEditor key={assignment.assignment_id} assignment={assignment} className={btn}
              disabled={!!busy || !!editing || refining || !!printing || !!refineText.trim()}
              onSave={async (endpoint, body) => {
                const result = await apiFetch(endpoint, { method: 'POST', body: JSON.stringify(body) });
                if (!onPage.current) return;
                offerAnswerSpace(teacher.teacher_id, body, assignment.assignment_id, result.assignment_id);
                openVersion(result);
              }} />
          )}
          {!blocked && !showingSlides && assignment.can_compact_homework && (
            <CompactHomework key={assignment.assignment_id} assignmentId={assignment.assignment_id} className={btn}
              disabled={!!busy || !!editing || refining || !!printing || !!refineText.trim()} onSaved={openVersion} />
          )}
          {!showingSlides && assignment.can_refresh_fraction_layout && (
            <button type="button" disabled={refining} onClick={() => refine('Refresh fraction layout', true)} className={btn}>
              <Sparkles className="w-4 h-4" /> Refresh fraction layout
            </button>
          )}
          {!blocked && !ownSheet && assignment.status === 'complete' && assignment.output_template_id !== 'label_diagram' && (
            <ExportMenu review={assignment.export_review} qtiPilot={assignment.qti_pilot === true}
              moodlePilot={assignment.moodle_pilot === true} assignmentId={assignment.assignment_id} isDeck={isDeck} variant={tab === 'teacher' ? 'teacher' : 'student'}
              initiallyOpen={studentSlidesRequested && !isDeck && tab === 'student'}
              studentSlidesOnly={!isDeck && !isKeyTerms && ((studentSlidesRequested && tab === 'student') || showingSlides)}
              keyTerms={isKeyTerms}
              label={isDeck ? 'Export teaching slides' : isKeyTerms ? 'Export key terms' : (studentSlidesRequested && tab === 'student') || showingSlides ? 'Export student slides' : 'Export worksheet'} className={btn} />
          )}
          <button type="button" disabled={blocked || !hasStudentCopy || !!busy} onClick={() => printStudent()} className={btn}>
            {busy === 'student' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Printer className="w-4 h-4" />}
            Print
          </button>
          {!ownSheet && <button type="button" disabled={!keyHtml || !!busy} onClick={() => openPdf('teacher', { download: true })} className={btn}>
            {busy === 'teacher-download' ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileDown className="w-4 h-4" />}
            {isKeyTerms ? 'Teacher PDF' : 'PDF with key'}
          </button>}
          <button type="button" disabled={blocked || !hasStudentCopy || !!busy} onClick={() => printStudent({ download: true })} className={btn}>
            {busy === 'student-download' ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileDown className="w-4 h-4" />}
            Student PDF
          </button>
          {!ownSheet && <button
            type="button"
            disabled={blocked || !html}
            onClick={() => downloadHtml(showingSlides ? stripMarks(html) : html, `${safeTitle} - ${tab === 'teacher' ? 'Answer Key' : showingSlides ? 'Student slides' : 'Student'}.html`)}
            className={btn}
          >
            <Download className="w-4 h-4" />
            HTML
          </button>}
        </div>
      </div>

      {review.isAssessment && assignment.status === 'complete' && (
        <AssessmentReview key={assignment.assignment_id} assignment={assignment} review={review} returnSearch={back.search}
          disabled={!!busy || editing || refining || !!printing || !!refineText.trim()}
          onCheckKey={teacher?.teacher_id && assignment.teacher_id === teacher.teacher_id ? checkKey : null} />
      )}
      {/* Google in plain sight here too (Phase 200): a teacher who asked for a Google Form looks for it on the
          sheet's own page, and the Export menu hides it. A Form already made answers with its link. */}
      {!blocked && !ownSheet && assignment.status === 'complete' && assignment.content_json && assignment.output_template_id !== 'label_diagram'
        && assignment.teacher_id === teacher?.teacher_id && (
        <GoogleButtons review={assignment.export_review} assignmentId={assignment.assignment_id}
          templateId={slidesMaterial ? 'student_slides' : assignment.output_template_id} label="Save to" className="mb-4" />
      )}

      {notice && (
        <div className="mb-4 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">{notice}</div>
      )}
      {!blocked && printClassId === assignment.class_id && (
        <RememberAnswerSpace key={assignment.assignment_id} teacherId={teacher?.teacher_id} assignment={assignment}
          disabled={!!busy || !!editing || refining || !!printing} />
      )}

      {/* Refine by message (Phase 1). Each refine stores a new version; the
          original stays as it was, so nothing a teacher tries is destructive. */}
      {!generating && !failed && assignment.content_json && !editing && (
        <div className="mb-6 bg-white rounded-xl border border-gray-200 shadow-sm p-4">
          <div className="flex items-center gap-2 mb-3">
            <Sparkles className="w-4 h-4 text-indigo-600" />
            <span className="text-sm font-medium text-gray-800">{isDeck ? 'Change these slides' : isKeyTerms ? 'Change these key terms' : 'Refine this sheet'}</span>
            <span className="text-xs text-gray-500">Say what to change. You get a new version; this one is kept.</span>
          </div>
          <div className="flex flex-wrap gap-2 mb-3">
            {(isDeck ? DECK_REFINE_CHIPS.filter((chip) => questions.length || !/questions/.test(chip))
              : isKeyTerms ? keyTermsChips(assignment).map((c) => c.text) : REFINE_CHIPS).map((chip) => (
              <button
                key={chip}
                type="button"
                disabled={refining || wordsPending}
                onClick={() => refine(chip)}
                className="text-xs px-2.5 py-1 rounded-full border border-gray-300 bg-gray-50 hover:bg-indigo-50 hover:border-indigo-300 text-gray-700 disabled:opacity-50"
              >
                {chip}
              </button>
            ))}
          </div>
          <form
            className="flex gap-2"
            onSubmit={(e) => { e.preventDefault(); refine(refineText); }}
          >
            <input
              type="text"
              value={refineText}
              onChange={(e) => setRefineText(e.target.value)}
              placeholder={isDeck ? 'e.g. make slide 4 simpler · add a slide on the heart · shorten it to 8 slides'
                : isKeyTerms ? 'e.g. say 3 more simply · add friction and gravity · take out 7'
                  : 'e.g. make 2 and 5 easier · add a word problem about pizza · make it 8 questions'}
              disabled={refining || wordsPending}
              className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            <button
              type="submit"
              disabled={refining || wordsPending || !refineText.trim()}
              className="action-primary px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2"
            >
              {refining ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              {refining ? 'Refining…' : 'Refine'}
            </button>
          </form>
          {refining && (
            <p className="mt-2 text-xs text-gray-500">
              {isDeck ? 'Changing the slides and checking every one again. Usually under a minute.'
                : isKeyTerms ? 'Starting the change. The words you did not name stay as they are.'
                  : 'Editing the stored questions and checking the changed answers. Usually a few seconds.'}
            </p>
          )}
          {wordsPending && (
            <p className="mt-2 text-xs text-gray-500">Save or undo the words you changed on the slides first.</p>
          )}
          {refineNote && (
            <p className="mt-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">{refineNote}</p>
          )}
        </div>
      )}

      {canEdit && !editing && html && !typingOnSlides && (
        <p className="mb-2 text-sm text-gray-600 flex items-center gap-1.5">
          <Pencil className="w-3.5 h-3.5" aria-hidden /> Click the sheet to edit it, or to add and remove questions.
        </p>
      )}
      {typingOnSlides && !wordsPending && (
        <p className="mb-2 text-sm text-gray-600 flex items-center gap-1.5">
          <Pencil className="w-3.5 h-3.5" aria-hidden /> Click any words on a slide and type to change them. Answers, choices,
          drawings, and adding or removing questions are under Edit.
        </p>
      )}
      {canEdit && (wordsPending || slideError) && (
        <div className="mb-2 flex flex-wrap items-center gap-2 text-sm bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
          {wordsPending && (
            <span className="text-amber-800 mr-auto">
              You changed words in {slideChanges === 1 ? '1 place' : `${slideChanges} places`} on the slides.
              Save them as a new version before you print, export or send to Classroom.
            </span>
          )}
          {wordsPending && (
            <button type="button" onClick={undoSlideWords} disabled={savingSlides} className={btn}>Undo</button>
          )}
          {wordsPending && (
            <button type="button" onClick={saveSlideWords} disabled={savingSlides}
              className="action-primary px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2">
              {savingSlides && <Loader2 className="w-4 h-4 animate-spin" />}
              {savingSlides ? 'Saving…' : 'Save as a new version'}
            </button>
          )}
          {slideError && <p className="w-full text-amber-700">{slideError}</p>}
        </div>
      )}
      {/* Preview of the stored copy. srcDoc keeps the API token out of the iframe. */}
      <div className={editing ? 'mb-6 grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_420px] gap-4 items-start' : ''}>
      {editing && (
        <div className="lg:order-2 lg:sticky lg:top-4">
          <SheetEditor key={assignment.assignment_id} assignmentId={assignment.assignment_id} editor={assignment.editor}
            focus={editing} onClose={() => setEditing(null)} onSaved={openVersion} />
        </div>
      )}
      <div className={`${editing ? 'lg:order-1 lg:sticky lg:top-4' : 'mb-6'} bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden`}>
        {generating && (
          <div className="p-10 text-center text-gray-500 text-sm flex items-center justify-center gap-2">
            <Loader2 className="w-4 h-4 animate-spin" /> Still generating. This page updates automatically.
          </div>
        )}
        {failed && (
          <div className="p-10 text-center text-red-600 text-sm">Generation failed{assignment.error ? `: ${assignment.error}` : '.'}</div>
        )}
        {ownSheet && (
          <div className="p-5">
            {!own ? <div className="py-8 flex justify-center"><Loader2 className="w-5 h-5 animate-spin text-gray-400" /></div>
              : own.failed ? <p className="text-sm text-red-600">This sheet could not be opened. Reload the page to try again.</p>
                : <>
                  {!own.ready && <p className="mb-3 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">{own.reason}</p>}
                  <OwnSheetEditor sheet={own} onSaved={setOwn} />
                </>}
          </div>
        )}
        {!ownSheet && !generating && !failed && showingSlides && !html && (
          slidesPreview?.error
            ? <div className="p-10 text-center text-red-600 text-sm">{slidesPreview.error}</div>
            : <div className="p-10 text-center text-gray-500 text-sm flex items-center justify-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin" /> Drawing the slides…
              </div>
        )}
        {!ownSheet && !generating && !failed && !(showingSlides && !html) && <VideoAnswerKey rows={tab === 'teacher' && assignment.video_answer_sources}>
        {html && isDeck && tab === 'student' && !canEdit ? (
          <ProjectionDeck key={assignment.assignment_id} title={assignment.title} html={html} notesHtml={keyHtml} />
        ) : html && typingOnSlides ? (
          <EditableSlides
            key={slidesFrame}
            title={`${assignment.title} (student slides)`}
            html={html}
            texts={slidesPreview.texts}
            edits={slideEdits}
            onType={(key, words) => { setSlideError(null); setSlideEdits((now) => ({ ...now, [key]: words })); }}
            onPick={(part) => setEditing({ part, at: Date.now() })}
          />
        ) : html ? (
          <ClickableSheet
            title={`${assignment.title} (${tab === 'teacher' ? 'answer key' : showingSlides ? 'student slides' : 'student'})`}
            html={html}
            part={editing?.part ?? null}
            onPick={canEdit && !refining ? (part) => setEditing({ part, at: Date.now() }) : null}
          />
        ) : (
          <div className="p-10 text-center text-gray-500 text-sm">No rendered copy is stored for this view.</div>
        )}
        </VideoAnswerKey>}
      </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
          <div className="flex items-center gap-2 mb-2">
            <BookOpen className="w-4 h-4 text-indigo-600" />
            <span className="text-sm font-medium text-gray-700">Standards</span>
          </div>
          <div className="flex flex-wrap gap-1">
            {(assignment.standards_ids || []).map(code => (
              <span key={code} className="inline-block bg-indigo-50 text-indigo-700 text-xs px-2 py-0.5 rounded-full">
                {code}
              </span>
            ))}
          </div>
        </div>

        <div className={`rounded-xl border shadow-sm p-4 ${qaOkay ? 'bg-emerald-50 border-emerald-200' : 'bg-amber-50 border-amber-200'}`}>
          <div className="flex items-center gap-2 mb-2">
            {qaOkay
              ? <CheckCircle className="w-4 h-4 text-emerald-600" />
              : <AlertCircle className="w-4 h-4 text-amber-600" />}
            <span className={`text-sm font-medium ${qaOkay ? 'text-emerald-700' : 'text-amber-700'}`}>
              QA Score: {qaReport.score || 0}/100
            </span>
          </div>
          {qaReport.readability?.review && <p>Review the reading level. The original prose has an estimated Flesch–Kincaid grade of {qaReport.readability.grade_estimate}.</p>}
          <p className={`text-xs ${qaOkay ? 'text-emerald-600' : 'text-amber-700'}`}>
            {review.needsReview ? 'Needs review' : qaReport.edit?.changed?.length || qaReport.edit?.added?.length ? 'You edited this sheet after it was checked'
              : qaOkay ? 'Content approved' : 'Needs review'}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
          <p className="text-sm font-medium text-gray-700 mb-1">Details</p>
          <div className="text-xs text-gray-500 space-y-1">
            <p>Template: <span className="text-gray-700 capitalize">{materialLabel}</span></p>
            <p>Format: <span className="text-gray-700">{assignment.output_format}</span></p>
            <p>Theme: <span className="text-gray-700 capitalize">{assignment.design_theme?.replace(/_/g, ' ')}</span></p>
            {assignment.renderer && <p>Rendered by: <span className="text-gray-700">{assignment.renderer}</span></p>}
          </div>
        </div>
      </div>

      <div className="mb-6">
        <h2 className="text-xl font-semibold text-gray-900 mb-3">Questions</h2>
        <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-12">#</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Question</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-32">Answer</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-24">Difficulty</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-24">Standard</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {questions.map((q, i) => (
                <tr key={i} className="hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3 text-gray-400">{q.question_number || i + 1}</td>
                  <td className="px-4 py-3 text-gray-800">{q.question_text?.slice(0, 120)}</td>
                  <td className="px-4 py-3 text-emerald-700 font-medium">{String(q.answer ?? '').slice(0, 40)}</td>
                  <td className="px-4 py-3">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${
                      q.difficulty === 'easy' ? 'bg-emerald-50 text-emerald-700' :
                      q.difficulty === 'hard' ? 'bg-red-50 text-red-700' :
                      'bg-amber-50 text-amber-700'
                    }`}>
                      {q.difficulty}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-indigo-600">{q.standard_code}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
