'use client';
import GoogleIcon from '@/components/GoogleIcon';
import { useCallback, useContext, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import PackagePicker from '@/components/create/PackagePicker';
import PackageSample from '@/components/create/PackageSample';
import { packageDraft, previewRequest } from '@/lib/packageRequest.mjs';
import { Send, Loader2, Plus, FileText, FileUp, Upload, ChevronDown } from 'lucide-react';
import MaterialIcon from '@/components/create/MaterialIcon';
import StudioStandardPicker from '@/components/create/StudioStandardPicker';
import { studioMaterialLabel } from '@/lib/studio.mjs';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import { apiFetch } from '@/lib/api';
import { previewWorksheet, downloadWorksheet, openInNewTab, friendlyError, worksheetCopyForClass } from '@/lib/worksheetLibrary';
import WorksheetPreviewModal from '@/components/worksheets/WorksheetPreviewModal';
import { ClassMenuActions } from '@/components/AppShell';
import { classStarters } from '@/components/create/classStarters';
import HumanitiesComposer from '@/components/create/HumanitiesComposer';
import { supportsHumanities, usesPhotographicArt } from '@/lib/humanities.mjs';
import './workspace.css';
import ThreadRail from '@/components/create/ThreadRail';
import TurnMessage from '@/components/create/TurnMessage';
import ArtifactPane from '@/components/create/ArtifactPane';
import { useClassroomDraftAvailability } from '@/components/integrations/ClassroomDraftButton';
import { generationDelayed, generationReadFailure, previewToggleText } from '@/lib/generationProgress.mjs';
import PrintDialog from '@/components/PrintDialog';
import OwnSheetUpload from '@/components/ownSheets/OwnSheetUpload';
import FileQuizUpload from '@/components/create/FileQuizUpload';
import { opensUpload } from '@/lib/fileQuiz.mjs';
import { keptIn } from '@/lib/ownSheets.mjs';
import { loadGoogleProviders } from '@/lib/googleIntegrations';
import { saveNowRun } from '@/lib/googleChoices.mjs';
import { isSlides, stagesFor } from '@/lib/materialView.mjs';
import StudentSupportSelect from '@/components/StudentSupportSelect';
import PracticePreferences, { SlideSpaceSelect } from '@/components/PracticePreferences';
import { offerAnswerSpace, RememberAnswerSpace } from '@/components/ClassAnswerSpace';
import { practiceChoices, worksheetSizes } from '@/lib/practicePreferences.mjs';
import { LEVELS, SLIDE_IMAGE_STYLES, SLIDE_KINDS, canChooseSupport, choiceHint, choiceTurn, filesFor, interventionTurn, itemFor, levelOf, makeTurn, moreItems, primaryQuizId } from '@/lib/makeChoices.mjs';
import { assessmentLabel, assessmentLink, assessmentPlan } from '@/lib/assessmentPlan.mjs';
import { applyKeyCheck } from '@/lib/assessmentReview.mjs';
import AssessmentPlanner from '@/components/create/AssessmentPlanner';
import InterventionReview from '@/components/create/InterventionReview';
import { scopedInsight } from '@/lib/gradingInsight.mjs';
import { iso, planningDay } from '@/lib/schoolWeek.mjs';
import { dayTurn, todayCard } from '@/lib/todayCard.mjs';
import useChatPictures from '@/components/chat/useChatPictures';
import { AttachPicture, PictureTray } from '@/components/chat/PictureTray';
import { canSend } from '@/lib/chatPictures.mjs';
import { videoProgress, videoTurn } from '@/lib/createVideo.mjs';
import { claimReaderVideo } from '@/lib/readerVideoReview.mjs';
import ReaderSourceReview from '@/components/create/ReaderSourceReview';
import { claimReaderSource } from '@/lib/readerSourceTransfer.mjs';
import ReaderVideoReview from '@/components/create/ReaderVideoReview';

const LAST_THREAD_KEY = 'lulia.create.thread';

function GenerationCost({ template, label }) {
  const [quote, setQuote] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    apiFetch('/api/v1/credits/check', {
      method: 'POST', signal: controller.signal, body: JSON.stringify({ template_id: template }),
    }).then(result => {
      if (!controller.signal.aborted) setQuote({ template, ...result });
    }).catch(() => { if (!controller.signal.aborted) setQuote(null); });
    return () => controller.abort();
  }, [template]);

  if (!quote?.enforced || quote.template !== template) return null;
  return <p className="text-sm" role="status">{label} · {quote.cost} {quote.cost === 1 ? 'credit' : 'credits'} to generate · {quote.balance} available.
    {!quote.sufficient && <> <Link href="/billing" className="cw-link">Get more credits</Link></>}
  </p>;
}

export default function CreatePage() {
  const { classes, activeClassId, activeClass, setActiveClassId, refreshClasses, loading: classesLoading } = useClassContext();
  const { teacher, loading: authLoading } = useAuth();
  const videoEnabled = teacher?.create_video_enabled === true;
  const studio = teacher?.workspace_environment === 'high_school';
  const materialLabel = (kind, label) => studio ? studioMaterialLabel(kind, label, kind) : label;
  const problemSet = materialLabel('worksheet', 'Worksheet');
  const [selectedStandard, setSelectedStandard] = useState(null);
  const classMenu = useContext(ClassMenuActions);
  const classroom = useClassroomDraftAvailability();
  const [revision, setRevision] = useState(0);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [opening, setOpening] = useState(false);
  const [threadId, setThreadId] = useState(null);
  const [threadTitle, setThreadTitle] = useState(null);
  const [threadClassId, setThreadClassId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [context, setContext] = useState({});
  const [artifacts, setArtifacts] = useState({});
  const [artifactId, setArtifactId] = useState(null);
  const [assignment, setAssignment] = useState(null);
  const [statusRefresh, setStatusRefresh] = useState(0);
  const [checkingStatus, setCheckingStatus] = useState(false);
  const [statusError, setStatusError] = useState(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [videoStatus, setVideoStatus] = useState('');
  const [reader, setReader] = useState(null);
  const [intervention, setIntervention] = useState(null);
  const review = intervention?.request && intervention.teacherId === teacher?.teacher_id
    && intervention.request.class_id === activeClass?.class_id ? intervention : null;
  const [busyCard, setBusyCard] = useState(null);
  const [error, setError] = useState(null);
  const [preview, setPreview] = useState(null);
  const [printingCard, setPrintingCard] = useState(null); // a shelf card in the Print dialog
  // Phase 140: what the first turn makes (a worksheet, slides of a kind, or one of More), and today's lesson for the
  // class with the day it is for once the teacher puts it in the topic box. Google waits in the pane's Save to row.
  const [choice, setChoice] = useState({ kind: 'worksheet' });
  const [moreOpen, setMoreOpen] = useState(false);
  const [today, setToday] = useState(null);
  const [usingDay, setUsingDay] = useState(null);
  // Made from the topic and the grade alone: no standard, subject or lesson plans (Phase 130). It stays with the thread.
  const [noStandards, setNoStandards] = useState(false);
  const router = useRouter();
  const [bundle, setBundle] = useState({});
  const [preparing, setPreparing] = useState(false);
  const [driveOn, setDriveOn] = useState(false);
  const [googleRun, setGoogleRun] = useState(null);
  // Phase 128: a worksheet the teacher already has. It is kept as their own, never as this thread's sheet.
  const [savingLevel, setSavingLevel] = useState(false);
  const [bringing, setBringing] = useState(false);
  const [brought, setBrought] = useState(null);
  // Phase 162: a quiz the teacher already has in a file. It is read into this thread, for a Google Form.
  const [fromFile, setFromFile] = useState(false);
  const listRef = useRef(null);
  const initialized = useRef(false);
  const selection = useRef(0);
  const observedClass = useRef(activeClassId);
  const previousClass = useRef(activeClassId);
  const heading = useRef(null);
  const composer = useRef(null);
  const operationBusy = useRef(false);
  // Pictures pasted, dropped or attached beside the message (Phase 144): Lulia reads them to see what to make.
  const pics = useChatPictures({ disabled: sending || opening });
  const clearPictures = pics.clear;

  function syncClass(id) {
    observedClass.current = id;
    setActiveClassId(id);
  }

  const resetThread = useCallback(() => {
    selection.current += 1;
    operationBusy.current = false;
    setSending(false); setOpening(false); setSheetOpen(false); setInput('');
    setBundle({}); setPreparing(false);
    setVideoStatus('');
    setIntervention(null);
    setThreadId(null); setThreadTitle(null); setThreadClassId(null);
    setMessages([]); setContext({}); setArtifacts({}); setArtifactId(null); setAssignment(null);
    setError(null); setGoogleRun(null); setBrought(null); setNoStandards(false);
    setChoice({ kind: 'worksheet' }); setMoreOpen(false); setUsingDay(null); setSelectedStandard(null);
    clearPictures();
    try { window.localStorage.removeItem(LAST_THREAD_KEY); } catch { /* ignore */ }
  }, [clearPictures]);

  async function openThread(id, { restoring = false, previewId = null } = {}) {
    setReader(null);
    setIntervention(null);
    const token = ++selection.current;
    setOpening(true); setError(null);
    try {
      const t = await apiFetch(`/api/v1/create/threads/${id}`);
      if (token !== selection.current) return;
      if (restoring && (t.class_id || null) !== activeClassId) return;
      const savedClass = t.class_id || null;
      if (studio && !classes.some(c => c.class_id === savedClass)) {
        setError('This thread is unavailable in your Studio periods.');
        return;
      }
      // Archived class threads remain available without activating an archived environment.
      if (!savedClass || classes.some(c => c.class_id === savedClass)) syncClass(savedClass);
      setThreadId(t.thread_id); setThreadTitle(t.title); setThreadClassId(savedClass);
      setMessages(t.messages || []); setContext(t.context || {}); setArtifacts(t.artifacts || {});
      setNoStandards(!!t.context?.no_standards); setSelectedStandard(null);
      const ids = t.artifact_ids || [];
      const openedPreview = ids.includes(previewId) ? previewId : null;
      setArtifactId(openedPreview || t.context?.artifact_id || ids[ids.length - 1] || null);
      setAssignment(null); setSheetOpen(!!openedPreview); setInput('');
      clearPictures();
      try { window.localStorage.setItem(LAST_THREAD_KEY, t.thread_id); } catch { /* ignore */ }
      if (!restoring) requestAnimationFrame(() => heading.current?.focus());
    } catch (e) {
      if (token === selection.current && !restoring) setError(friendlyError(e, 'Could not open that thread.'));
    } finally {
      if (token === selection.current) setOpening(false);
    }
  }

  useEffect(() => {
    // Also handles creating or archiving a class through the shared class dialog.
    if (previousClass.current === activeClassId) return;
    previousClass.current = activeClassId;
    if (observedClass.current !== activeClassId) {
      observedClass.current = activeClassId;
      resetThread();
    }
  }, [activeClassId, resetThread]);

  useEffect(() => {
    if (authLoading || (studio && classesLoading) || initialized.current) return;
    // A Reader selection always opens on its own, even if the one-use handoff expired.
    const hash = window.location.hash;
    if (/^#reader-source(?:=|$)/i.test(hash)) {
      if (!teacher?.onboarding_complete || classesLoading) return;
      initialized.current = true;
      window.history.replaceState(window.history.state, '', '/create');
      const pending = { teacherId: teacher.teacher_id, mode: 'source', status: 'waiting' };
      setReader(pending);
      const finish = (status, source) => setReader(current => current === pending ? { ...pending, status, source } : current);
      apiFetch('/api/v1/config').then(async config => {
        if (config.reader_sources_mode !== 'public') return finish('off');
        const source = await claimReaderSource(window.chrome?.runtime, hash);
        finish(source ? 'ready' : 'expired', source);
      }).catch(() => finish('unavailable'));
      return;
    }
    if (/^#reader-video(?:=|$)/i.test(hash)) {
      if (!teacher?.onboarding_complete) return;
      initialized.current = true;
      window.history.replaceState(window.history.state, '', '/create');
      const pending = { teacherId: teacher.teacher_id, status: videoEnabled ? 'waiting' : 'off' };
      setReader(pending);
      if (videoEnabled) {
        claimReaderVideo(window.chrome?.runtime, hash).then(video => {
          // Dismissing this review or choosing a thread wins over a late extension reply.
          setReader(current => current === pending ? { ...pending, status: video ? 'ready' : 'expired', video } : current);
        });
      }
      return;
    }
    const query = new URLSearchParams(window.location.search);
    if (query.has('purpose') && classesLoading) return;
    if (query.has('intervention')) {
      if (classesLoading) return;
      initialized.current = true;
      window.history.replaceState(window.history.state, '', '/create');
      // Preserve the saved conversation. This review cannot edit it, switch classes or start generation.
      const request = interventionTurn(query);
      setIntervention({ teacherId: teacher?.teacher_id, request: teacher?.teacher_id && request?.class_id === activeClassId
        && activeClass ? request : null });
      return;
    }
    initialized.current = true;
    if (query.get('upload')) {
      window.history.replaceState(window.history.state, '', '/create');
      setBringing(true);
      return;
    }
    // A linked conversation, with a specific preview when returning from Google consent.
    const linked = query.get('thread');
    if (linked && /^[0-9a-f-]{36}$/i.test(linked)) {
      window.history.replaceState(null, '', '/create');
      openThread(linked, { previewId: query.get('artifact') });
      return;
    }
    // What to make from a standard or an HMH lesson, chosen on Curriculum (Phase 132), or from a day's lesson, chosen
    // in that day's window on Next Week or the Calendar (Phase 160).
    const asked = makeTurn(window.location.search);
    if (asked) {
      window.history.replaceState(null, '', '/create');
      resetThread();
      if (query.has('purpose')) {
        const setup = assessmentLink(asked, query.get('purpose'), classes);
        if (!setup) {
          setError('Choose an available class and assessment in Curriculum.');
          return;
        }
        syncClass(asked.class_id);
        setChoice(setup);
        return;
      }
      if (studio && !classes.some(c => c.class_id === asked.class_id)) {
        setError('Choose one of your Studio periods to create this material.');
        return;
      }
      syncClass(asked.class_id);
      sendTurn({ ...asked, no_standards: false });
      return;
    }
    let last = null;
    try { last = window.localStorage.getItem(LAST_THREAD_KEY); } catch { /* ignore */ }
    if (last && !studio) openThread(last, { restoring: true });
  }, [authLoading, classesLoading, studio, teacher?.onboarding_complete, videoEnabled]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!review || review.insight || review.problem) return;
    const { class_id, summary_id, intervention_question } = review.request;
    const params = new URLSearchParams({ class_id, assignment_id: summary_id, question_number: intervention_question });
    const controller = new AbortController();
    const finish = result => {
      if (!controller.signal.aborted) setIntervention(current => current === review ? { ...review, ...result } : current);
    };
    apiFetch(`/api/v1/lulia/insights?${params}`, { signal: controller.signal }).then(data => {
      const insight = scopedInsight(data, class_id, summary_id);
      if (insight?.question_number === intervention_question && insight.focus) finish({ insight });
      else finish({ problem: 'The class results have changed. Return to Grades and choose a material again.' });
    }).catch(e => finish({ problem: friendlyError(e, 'Lulia couldn’t check the approved results. Try again.') }));
    return () => controller.abort();
  }, [review]);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDriveOn(!!providers.drive?.enabled); });
    return () => { live = false; };
  }, []);

  // Today's lesson for the class open, on the teacher's first day still to plan (Phase 140). An answer for a class
  // the teacher has left is dropped: Create keeps its place across classes (decision 64).
  useEffect(() => {
    if (!activeClassId || threadId) return undefined;
    let live = true;
    const classId = activeClassId;
    apiFetch(`/api/v1/create/today?class_id=${encodeURIComponent(classId)}&start=${iso(planningDay(new Date()))}`)
      .then((r) => { if (live) setToday({ classId, lesson: r?.lesson || null }); })
      .catch(() => { if (live) setToday({ classId, lesson: null }); });
    return () => { live = false; };
  }, [activeClassId, threadId]);

  // Keep the newest turn in view.
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, sending]);

  // Read the selected assignment. Very old jobs need fewer background checks,
  // but a teacher can always request its current status immediately.
  useEffect(() => {
    setStatusError(null);
    setCheckingStatus(false);
    if (!artifactId) { setAssignment(null); return undefined; }
    const current = artifacts[artifactId];
    let cancelled = false;
    let timer;
    async function fetchAssignment() {
      try {
        const a = await apiFetch(`/api/v1/assignments/${artifactId}`);
        if (cancelled) return;
        setStatusError(null);
        setArtifacts((prev) => ({
          ...prev,
          [artifactId]: {
            ...(prev[artifactId] || {}),
            assignment_id: artifactId,
            title: a.title, status: a.status, stage: a.stage,
            created_at: a.created_at || prev[artifactId]?.created_at,
            generation_started_at: a.generation_started_at || prev[artifactId]?.generation_started_at,
            stage_label: stagesFor({ output_template_id: a.output_template_id, delivery: a.work_order?.delivery })
              .find((s) => s.id === a.stage)?.label || null,
            output_template_id: a.output_template_id,
            delivery: a.work_order?.delivery || null,
            template_label: a.work_order?.assessment_plan ? assessmentLabel(a.work_order.assessment_plan.purpose)
              : prev[artifactId]?.template_label || a.output_template_id?.replace(/_/g, ' '),
            version: a.version, question_count: a.question_count, class_id: a.class_id, error: a.error,
            activity_url: a.file_paths?.activity_url || prev[artifactId]?.activity_url || null,
            slide_count: a.content_json?.deck?.slide_count || prev[artifactId]?.slide_count || null,
            editable: !!a.content_json,
            trust: a.status === 'complete' ? a.trust : prev[artifactId]?.trust,
          },
        }));
        if (a.status === 'complete') {
          if (a.trust?.release_blocked) setGoogleRun(was => was?.assignmentId === artifactId ? null : was);
          setAssignment(a);
        }
        if (a.status === 'generating') {
          timer = setTimeout(fetchAssignment, generationDelayed(a) ? 60_000 : 2000);
        }
      } catch (e) {
        if (cancelled) return;
        const { unavailable, retryAfterMs } = generationReadFailure(e, artifactId, current?.status === 'generating');
        if (unavailable) {
          setAssignment(null);
          setArtifacts(prev => ({ ...prev, [artifactId]: unavailable }));
          return;
        }
        setStatusError(friendlyError(e, 'Could not check the generation status.'));
        if (retryAfterMs) timer = setTimeout(fetchAssignment, retryAfterMs);
      } finally {
        if (!cancelled) setCheckingStatus(false);
      }
    }
    if (current?.status !== 'failed' && current?.status !== 'unavailable') {
      setCheckingStatus(true);
      fetchAssignment();
    }
    return () => { cancelled = true; clearTimeout(timer); };
  }, [artifactId, artifacts[artifactId]?.status, statusRefresh]); // eslint-disable-line react-hooks/exhaustive-deps

  // What a turn answered with, put on the page: the thread, its reply and the thing it made.
  function takeTurn(r) {
    setThreadId(r.thread_id); setThreadTitle(r.title); setThreadClassId(r.class_id);
    setContext(r.context || {});
    setNoStandards(!!r.context?.no_standards);      // said in the message, or turned off by a code the teacher typed
    setArtifacts((prev) => ({ ...prev, ...(r.artifacts || {}) }));
    setMessages((prev) => [...prev, r.message]);
    if (r.message?.artifact_id) {
      setArtifactId(r.message.artifact_id);
      setSheetOpen(true);
    }
    // A quiz asked for as a Google Form (Phase 200): its Google Form button is pressed for the teacher. The
    // buttons show only once the quiz is ready, so the press waits for that by itself.
    const now = saveNowRun(r.message);
    if (now) setGoogleRun({ ...now, nonce: Date.now() });
  }

  // The upload window read a file (Phase 162): its turn is taken like a typed one.
  function takeFileTurn(r, names) {
    setError(null);
    setMessages((prev) => [...prev, { id: `local-${Date.now()}`, role: 'teacher', text: `Uploaded ${names}` }]);
    takeTurn(r);
    try { window.localStorage.setItem(LAST_THREAD_KEY, r.thread_id); } catch { /* ignore */ }
    setRevision(n => n + 1);
  }

  async function sendTurn(body) {
    if (operationBusy.current || opening) return;
    operationBusy.current = true;
    const token = selection.current;
    setSending(true); setError(null);
    setVideoStatus(videoEnabled ? videoProgress(body, activeClass?.grade_level) : '');
    const sent = !!body.message || body.pictures?.length > 0;
    if (sent) setMessages((prev) => [...prev, { id: `local-${Date.now()}`, role: 'teacher', text: body.message || '', pictures: body.pictures }]);
    try {
      const r = await apiFetch('/api/v1/create/turns', {
        method: 'POST',
        body: JSON.stringify(body.action === 'from_reader' || body.intervention_question ? body : {
          thread_id: threadId, class_id: threadId ? null : activeClassId || null,
          artifact_id: artifactId || null,   // edits apply to the sheet on screen, not just the latest
          no_standards: noStandards,
          ...body,
        }),
      });
      if (token !== selection.current) return;
      takeTurn(r);
      if (r.message?.kind === 'own_sheet') setBringing(true);
      if (opensUpload(r.message)) setFromFile(true);
      if (r.message?.kind === 'save_class' && r.class_id) {
        await refreshClasses?.();
        if (token !== selection.current) return;
        syncClass(r.class_id);
      }
      try { window.localStorage.setItem(LAST_THREAD_KEY, r.thread_id); } catch { /* ignore */ }
      setRevision(n => n + 1);
      return r;
    } catch (e) {
      if (token === selection.current) {
        if (body.intervention_question && [400, 404, 409, 422].includes(e.status)) {
          // A rejected selection must be checked again before the teacher can retry generation.
          const problem = friendlyError(e, 'Return to Grades and choose a material again.');
          setIntervention(current => current === review ? { ...review, insight: null, problem } : current);
          return;
        }
        setError(friendlyError(e, 'That turn did not go through.'));
        if (body.message && !reader) setInput(body.message);
        if (sent) setMessages(prev => prev[prev.length - 1]?.id?.startsWith('local-') ? prev.slice(0, -1) : prev);
      }
    } finally {
      if (token === selection.current) { operationBusy.current = false; setSending(false); setVideoStatus(''); }
    }
  }

  async function saveWorksheetLayout(endpoint, body) {
    if (operationBusy.current || opening) throw new Error('Wait for the current change to finish.');
    operationBusy.current = true;
    const token = selection.current;
    setSending(true);
    try {
      const result = await apiFetch(endpoint, { method: 'POST', body: JSON.stringify(body) });
      if (selection.current !== token) return;
      // Drop the old preview and pending export. The new ID loads its own student copy and key.
      offerAnswerSpace(teacher?.teacher_id, body, artifactId, result?.message?.artifact_id);
      setAssignment(null);
      setGoogleRun(null);
      setError(null);
      takeTurn(result);
      setRevision(n => n + 1);
    } finally {
      if (selection.current === token) { operationBusy.current = false; setSending(false); }
    }
  }

  async function previewPackage(text) {
    if (draft.issue) return;
    const token = selection.current;
    operationBusy.current = true;
    setPreparing(true); setError(null);
    try {
      const request = previewRequest(activeClassId, text, draft);
      const preview = await apiFetch('/api/v1/next-week/preview', {
        method: 'POST', body: JSON.stringify(request),
      });
      if (token !== selection.current) return;
      if (!preview?.plan_id) throw new Error('No plan was saved. Please try the preview again.');
      const params = new URLSearchParams({ plan: preview.plan_id, week: request.week_start });
      router.push('/next-week?' + params.toString());
    } catch (error) {
      if (token === selection.current) {
        setError(friendlyError(error, 'Could not prepare the plan. Check the school dates and try again.'));
        operationBusy.current = false;
        setPreparing(false);
      }
    }
  }

  function submit(e) {
    e?.preventDefault?.();
    const text = input.trim() || skillTopic;
    const standard = fresh && selectedStandard;
    if ((!standard && !source && !canSend(text, pics.pictures)) || operationBusy.current || opening || (fresh && !firstTurn)) return;
    if (draft) return previewPackage(text);
    if (source) {
      sendTurn({ ...source, ...firstTurn, no_standards: false });
      return;
    }
    setInput('');
    const onDay = fresh ? dayTurn(usingDay, text) : null;
    setUsingDay(null);
    // The pictures go with this message. They come back to the box only if it did not go through.
    const taken = pics.take();
    const token = selection.current;
    const said = taken.ids.length ? { message: text, pictures: taken.ids } : { message: text };
    // The first turn carries the choice; a day's lesson always names its kind, a worksheet included.
    const catalogTurn = standard && { ...said, ...firstTurn, action: 'from_catalog',
      catalog_standard_id: standard.row.standard_id, catalog_grade: standard.grade, no_standards: false };
    sendTurn(catalogTurn || (!fresh ? said : onDay ? { ...said, template_id: 'worksheet', ...firstTurn, ...onDay } : { ...said, ...firstTurn }))
      .then((r) => { if (r || token !== selection.current) pics.done(taken); else pics.putBack(taken); });
  }

  function chooseKind(kind) {
    setBundle(kind === 'worksheet' && draft ? {mode:'off'} : {});
    setChoice((was) => (kind === was.kind ? was : { kind, studentSupport: was.studentSupport }));
    setMoreOpen(false);
  }

  function putLessonInBox() {
    if (!card) return;
    setSelectedStandard(null);
    setInput(today.lesson.title);
    setUsingDay({ date: today.lesson.date, title: today.lesson.title, dayName: card.dayName });
    requestAnimationFrame(() => composer.current?.focus());
  }

  // Google Slides pressed on a sheet: Lulia makes the slides, then the save runs on them.
  async function makeSlidesForGoogle() {
    const r = await sendTurn({ message: 'Make slides for this', action: 'slides', google: 'slides' });
    const deck = r?.message?.kind === 'slides' ? r.message.artifact_id : null;
    if (deck) setGoogleRun({ kind: 'slides', assignmentId: deck, nonce: Date.now() });
    return null;
  }

  async function onAction(action) {
    if (action.type === 'from_video') {
      const turn = videoEnabled && videoTurn(action);
      return turn ? sendTurn(turn) : undefined;
    }
    if (action.type === 'make') {
      return sendTurn({ action: 'make', template_id: action.template_id, shaped_like: action.shaped_like || undefined,
        illustrate_worksheet: action.illustrate_worksheet || undefined });
    }
    // Slides of the sheet on screen: to teach from (one model call), or for students to fill in (none).
    if (action.type === 'slides' || action.type === 'student_slides') return sendTurn({ message: action.label, action: action.type });
    if (action.type === 'save_class') return sendTurn({ action: 'save_class' });
    if (action.type === 'own_sheet') { setBringing(true); return undefined; }
    if (action.type === 'file_quiz') { setFromFile(true); return undefined; }
    // A Google button in the thread: open that material and press its Google button.
    if (action.type === 'google' && action.assignment_id) {
      setArtifactId(action.assignment_id);
      setSheetOpen(true);
      setGoogleRun({ kind: action.kind, assignmentId: action.assignment_id, nonce: Date.now() });
      return undefined;
    }
    // Label the Diagram (Phase 49): the online activity for a library drawing.
    if (action.type === 'diagram_activity') {
      return sendTurn({ action: 'diagram_activity', diagram_id: action.diagram_id, parts: action.parts || undefined });
    }
    return undefined;
  }

  // Trust (Phase 4): the answer key is Haiku-checked before the first print of a
  // sheet nobody has checked yet (a shelf copy, say); the verdict sticks to the row.
  async function onCheckKey(assignmentId) {
    const token = selection.current;
    const r = await apiFetch(`/api/v1/assignments/${assignmentId}/check-key`, { method: 'POST' });
    if (r?.trust && token === selection.current) {
      setAssignment(prev => applyKeyCheck(prev, assignmentId, r));
      if (r.trust.release_blocked) setGoogleRun(was => was?.assignmentId === assignmentId ? null : was);
      setArtifacts((prev) => ({ ...prev, [assignmentId]: { ...(prev[assignmentId] || {}), trust: r.trust } }));
    }
    return r?.trust || null;
  }

  async function onReport(assignmentId, message, questionNumber, category) {
    return apiFetch(`/api/v1/assignments/${assignmentId}/report`, {
      method: 'POST',
      body: JSON.stringify({ message, question_number: questionNumber || null, category }),
    });
  }

  async function onPreview(ws, variant = 'student') {
    setPreview({ worksheet: ws, variant, url: null, loading: true, error: null });
    try {
      const r = await previewWorksheet(ws.activity_id, variant);
      setPreview((p) => (p && p.worksheet.activity_id === ws.activity_id ? { ...p, url: r.url, loading: false } : p));
    } catch (e) {
      setPreview((p) => (p ? { ...p, loading: false, error: friendlyError(e, 'Preview failed.') } : p));
    }
  }

  async function onUse(ws) {
    setBusyCard(ws.activity_id);
    try {
      await sendTurn({ action: 'use_shelf', activity_id: ws.activity_id });
      setPreview(null);
    } finally {
      setBusyCard(null);
    }
  }

  function onDownload(ws, format) {
    openInNewTab(async () => (await downloadWorksheet(ws.activity_id, format)).url);
  }

  async function onSend(classId, assignedDate) {
    if (!threadId || !artifactId || opening || operationBusy.current) return;
    operationBusy.current = true;
    setSending(true); setError(null);
    try {
      const r = await apiFetch(`/api/v1/create/threads/${threadId}/send`, {
        method: 'POST', body: JSON.stringify({ assignment_id: artifactId, class_id: classId, assigned_date: assignedDate }),
      });
      if (r?.artifact) setArtifacts((prev) => ({ ...prev, [artifactId]: { ...(prev[artifactId] || {}), ...r.artifact } }));
      return r;
    } finally {
      operationBusy.current = false;
      setSending(false);
    }
  }

  const currentArtifact = artifactId ? artifacts[artifactId] : null;
  const scope = (threadId ? threadClassId : activeClassId) || 'none';
  const busy = sending || opening || preparing;
  const fresh = !threadId && !messages.length && !sending;
  const viewing = !!artifactId && sheetOpen;
  const starters = classStarters(activeClass);
  const level = levelOf(activeClass);
  const photoClass = usesPhotographicArt(activeClass?.subject);
  const quizId = primaryQuizId(driveOn);
  const selectedItem = choice.kind !== 'worksheet' && choice.kind !== 'slides' ? itemFor(choice.kind) : null;
  const moreItem = choice.kind === quizId ? null : selectedItem;
  const assessing = fresh && selectedItem?.template === 'quiz_test';
  const source = assessing && choice.source;
  const delivery = choice.file || (choice.kind === 'google_form' ? 'form' : 'pdf');
  // Attached originals, examples and videos have their own fidelity rules.
  const copying = assessing && delivery === 'form' && pics.pictures.length > 0 && !input.trim() && !selectedStandard;
  const sourceNote = !assessing ? '' : copying ? 'The Form keeps the questions in your file. Enter a topic to make new questions like these.'
    : pics.pictures.length ? 'The example sets the question structure. Remove it to use your assessment plan.'
      : videoEnabled && videoProgress({ message: input }, activeClass?.grade_level || '4')
        ? 'Video questions follow the source. Remove the link to use your assessment plan.' : '';
  const assessment = assessing && assessmentPlan(choice.plan, { grade: activeClass?.grade_level, level });
  const hasTaughtCodes = assessment?.plan?.skills.some(s => s.code);
  const skillTopic = assessment && !sourceNote && !selectedStandard
    ? assessment.plan.skills.map(s => s.name).join(', ') : '';
  const canUsePreferences = fresh && activeClassId && !noStandards &&
    !pics.pictures.length && !selectedStandard && !/https?:\/\//i.test(input);
  const canAdjust = canUsePreferences && choice.kind === 'worksheet';
  const canAdjustSlides = canUsePreferences && choice.kind === 'slides' && choice.slides === 'student_slides';
  const worksheetChoices = worksheetSizes(activeClass?.grade_level);
  const offerPackage = canAdjust && !usingDay && !choice.studentSupport;
  const draft = offerPackage ? packageDraft(input, bundle) : null;
  const practice = canAdjustSlides
    ? practiceChoices({ student_slide_space: choice.slideSpace }, { slides: true, worksheet: false })
    : canAdjust && practiceChoices(choice.practice, { choices: worksheetChoices, studentSupport: choice.studentSupport });
  const turn = choiceTurn(photoClass ? { ...choice, imageStyle: 'photorealistic' } : choice, driveOn);
  const baseTurn = turn && practice ? { ...turn, practice_preferences: practice } : turn;
  const firstTurn = !baseTurn || (!sourceNote && assessment?.error) || (source && source.class_id !== activeClassId) ? null
    : assessment && choice.plan && !sourceNote ? { ...baseTurn, assessment_plan: assessment.plan } : baseTurn;
  const card = fresh && !source && activeClassId && today?.classId === activeClassId ? todayCard(today.lesson, activeClass?.name) : null;
  const onDayNow = fresh ? dayTurn(usingDay, input) : null;

  // How hard this class's work is, kept on the class for everything made next (Phase 132).
  async function saveLevel(next) {
    setSavingLevel(true); setError(null);
    try {
      await apiFetch('/api/v1/next-week/class-settings', { method: 'PUT', body: JSON.stringify({ class_id: activeClassId, level: next }) });
      await refreshClasses?.();
    } catch (e) {
      setError(friendlyError(e, 'Lulia couldn’t save that level.'));
    } finally {
      setSavingLevel(false);
    }
  }

  function selectClass(value) {
    if (value === 'add') return classMenu?.add();
    if (value === 'edit' || value === 'archive') return classMenu?.edit(activeClassId, value);
    resetThread();
    syncClass(value === 'none' ? null : value);
  }

  function newThread() {
    setReader(null);
    resetThread();
    requestAnimationFrame(() => composer.current?.focus());
  }

  if (studio && !activeClass?.course_id) return (
    <section className="cw-workspace cw-chat">
      <h1>Create</h1>
      {classesLoading ? <p role="status">Loading periods…</p> : <Link className="cw-button" href="/studio">Choose a Studio period</Link>}
    </section>
  );

  return (
    <div className="cw-workspace">
      <header className="cw-toolbar">
        <label htmlFor="cw-class">Create</label>
        <select id="cw-class" aria-label="Current class" value={scope} disabled={busy} onChange={e => selectClass(e.target.value)}>
          {scope === 'none' && <option value="none">No class</option>}
          {classes.map(c => <option key={c.class_id} value={c.class_id}>
            {studio ? [c.course_name, c.period || c.name].filter(Boolean).join(' · ') : c.name}
          </option>)}
          {scope !== 'none' && !classes.some(c => c.class_id === scope) && <option value={scope}>{context.class_name || 'Archived class'}</option>}
          {!studio && <option value="add">Add a class…</option>}
          {!studio && scope === activeClassId && activeClass && <optgroup label="Current class"><option value="edit">Edit class details…</option><option value="archive">Archive class…</option></optgroup>}
        </select>
        {scope !== 'none' && scope === activeClassId && activeClass && !assessing && (
          <select aria-label="Level for this class" title={LEVELS.find(l => l.id === level)?.hint} value={level} disabled={busy || savingLevel} onChange={e => saveLevel(e.target.value)}>
            {LEVELS.map(l => <option key={l.id} value={l.id}>Level: {l.label.toLowerCase()}</option>)}
          </select>
        )}
        <button type="button" className="cw-button cw-new" disabled={busy} onClick={newThread}><Plus size={15} /> New thread</button>
      </header>

      <div className={`cw-layout${viewing ? ' cw-viewing' : ''}`}>
        {intervention ? (
          <InterventionReview review={review} busy={busy} error={error} Cost={GenerationCost}
            onDismiss={newThread} onRetry={() => setIntervention({ ...review, problem: null })}
            onCreate={async templateId => {
              if (!review?.insight || threadId || artifactId || review.request.class_id !== activeClassId) return;
              if (await sendTurn({ ...review.request, template_id: templateId })) setIntervention(null);
            }} />
        ) : reader?.mode === 'source' ? (
          <ReaderSourceReview key={scope} status={reader.teacherId === teacher?.teacher_id ? reader.status : 'off'}
            source={reader.source} activeClass={activeClass} busy={busy} error={error}
            onDismiss={newThread} Cost={GenerationCost} onCreate={async body => {
              if (reader.teacherId !== teacher?.teacher_id || body.class_id !== activeClassId) return;
              if (await sendTurn(body)) setReader(null);
            }} />
        ) : reader ? (
          <ReaderVideoReview key={scope} status={videoEnabled && reader.teacherId === teacher?.teacher_id ? reader.status : 'off'}
            video={reader.video} activeClass={activeClass} busy={busy} progress={videoStatus} error={error}
            onDismiss={newThread} Cost={GenerationCost} onCreate={async body => {
              if (!videoEnabled || reader.teacherId !== teacher?.teacher_id) return;
              if (await sendTurn(body)) setReader(null);
            }} />
        ) : (
        <section className="cw-panel cw-chat">
          <h1 tabIndex={-1} ref={heading}><img src="/icons/chalkboard.svg" alt="" width="32" height="32" />{threadTitle || (fresh ? 'What are you making?' : 'What are you teaching?')}</h1>
          {fresh && <p className="cw-intro">{source
            ? 'Review the plan, then create the assessment when you’re ready.'
            : 'Pick a format or describe what you need.'}</p>}
          {fresh && <div className="cw-kinds" role="group" aria-label="What to make">
            <button type="button" className="cw-kind" aria-pressed={!draft && choice.kind === 'worksheet'} disabled={busy} onClick={() => chooseKind('worksheet')}>
              <MaterialIcon kind="worksheet" />
              <strong>{problemSet}</strong>
              <span>Print with an answer key</span>
            </button>
            <button type="button" className="cw-kind" aria-pressed={choice.kind === 'slides'} disabled={busy} onClick={() => chooseKind('slides')}>
              <MaterialIcon kind={driveOn ? 'google_slides' : 'slides'} />
              <strong>{driveOn ? 'Google Slides' : 'Slides'}</strong>
              <span>Teach or assign slides</span>
            </button>
            <button type="button" className="cw-kind" aria-pressed={choice.kind === quizId} disabled={busy} onClick={() => chooseKind(quizId)}>
              <MaterialIcon kind={quizId} />
              <strong>Quiz or test</strong>
              <span>{driveOn ? 'Print or Google Forms' : 'Plan skills and points'}</span>
            </button>
            <button type="button" className={`cw-kind${moreItem ? ' cw-on' : ''}`} aria-expanded={moreOpen} aria-controls="cw-more" disabled={busy}
              onClick={() => setMoreOpen(open => !open)}>
              <MaterialIcon kind={moreItem?.id || 'more'} />
              <strong>{moreItem ? materialLabel(moreItem.id, moreItem.label) : 'More'} <ChevronDown size={13} aria-hidden="true" /></strong>
              <span>{moreItem ? `${moreItem.hint}. More to choose from` : studio ? 'Bell ringers, exit tickets…' : 'Warm-ups, exit tickets…'}</span>
            </button>
          </div>}
          {offerPackage && <PackagePicker draft={draft} disabled={busy} change={values => {
            setMoreOpen(false);
            setBundle(current => ({ ...current, ...values }));
          }} />}
          {fresh && moreOpen && <div id="cw-more" className="cw-more" role="group" aria-label="More to make">
            {moreItems(driveOn).map(item => (
              <button type="button" key={item.id} aria-pressed={choice.kind === item.id} disabled={busy}
                onClick={() => { chooseKind(item.id); composer.current?.focus(); }}>
                <MaterialIcon kind={item.id} size={24} />
                <strong>{materialLabel(item.id, item.label)}</strong>
                <span>{item.hint}</span>
              </button>
            ))}
          </div>}
          {fresh && choice.kind === 'slides' && <fieldset className="cw-slide-kinds">
            <legend>Which slides?</legend>
            <div>{SLIDE_KINDS.map(k => (
              <label key={k.id}>
                <input type="radio" name="cw-slides" value={k.id} checked={choice.slides === k.id} disabled={busy}
                  onChange={() => setChoice((current) => ({ ...current, slides: k.id }))} />
                <span><strong>{k.label}</strong><small>{k.hint}</small></span>
              </label>
            ))}</div>
          </fieldset>}
          {source && <p className="cw-intro">From {source.standard_code ? `standard ${source.standard_code}`
            : source.day ? `the lesson on ${source.day}` : `HMH lesson ${source.lesson_key}`}</p>}
          {assessment && <AssessmentPlanner key={scope} classId={!noStandards && !selectedStandard && !source?.standard_code && activeClassId} disabled={busy} sourceNote={sourceNote}
            draft={choice.plan} result={assessment} files={filesFor(itemFor('quiz_test'), driveOn)} file={delivery}
            onFile={file => setChoice(current => ({ ...current, file }))}
            onChange={plan => setChoice(current => ({ ...current, plan }))} />}
          {fresh && !draft && !copying && canChooseSupport(choice.kind === 'slides' ? choice.slides : choice.kind) &&
            <StudentSupportSelect value={choice.studentSupport} disabled={busy}
              saved={choice.kind === 'slides' && choice.slides === 'student_slides' ? activeClass?.template_prefs?.student_slide_intro : undefined}
              onChange={studentSupport => setChoice(current => ({ ...current, studentSupport }))} />}
          {canAdjustSlides && <fieldset disabled={busy} className="mt-3 min-w-0 text-sm text-[var(--text-dark)]">
            <SlideSpaceSelect only value={choice.slideSpace} saved={activeClass?.template_prefs?.student_slide_space}
              onChange={slideSpace => setChoice(current => ({ ...current, slideSpace }))} />
          </fieldset>}
          {canAdjust && !draft && <PracticePreferences value={practice} saved={activeClass?.template_prefs} choices={worksheetChoices}
            disabled={busy} studentSupport={choice.studentSupport}
            change={next => setChoice(current => ({ ...current, practice: next }))} />}
          {fresh && choice.kind === 'slides' && choice.slides && <fieldset className="cw-slide-kinds">
            <legend>Image style</legend>
            <div>{SLIDE_IMAGE_STYLES.filter(style => !photoClass || style.id === 'photorealistic').map(style => (
              <label key={style.id}>
                <input type="radio" name="cw-slide-image-style" value={style.id} disabled={busy}
                  checked={(photoClass ? 'photorealistic' : choice.imageStyle || 'standard') === style.id}
                  onChange={() => setChoice((current) => ({ ...current, imageStyle: style.id }))} />
                <span><strong>{style.label}</strong></span>
              </label>
            ))}</div>
          </fieldset>}
          {fresh && !draft && !source && !hasTaughtCodes && studio && activeClass?.course_id && <StudioStandardPicker key={activeClassId}
            section={activeClass} stateCode={teacher.state_code} selected={selectedStandard}
            onSelect={value => { setSelectedStandard(value); setNoStandards(false); setUsingDay(null); }} />}
          {card && !draft && <section className="cw-today" aria-labelledby="cw-today-title">
            <p className="cw-today-when">{card.heading}</p>
            <h2 id="cw-today-title">{today.lesson.title}</h2>
            <p className="cw-today-meta">{card.standards.map(code => <span key={code} className="cw-chip">{code}</span>)}{card.source}</p>
            <button type="button" className="cw-today-use" disabled={busy} onClick={putLessonInBox}>{card.button}</button>
          </section>}
          <div ref={listRef} className="cw-messages" hidden={fresh && !error}>
            {messages.map((m) => (
              <TurnMessage
                key={m.id}
                message={m}
                videoEnabled={videoEnabled}
                latest={m === messages.at(-1)}
                artifacts={artifacts}
                selectedArtifactId={artifactId}
                busy={busyCard || (busy ? 'turn' : null)}
                onAction={onAction}
                onPreview={onPreview}
                onUse={onUse}
                onDownload={onDownload}
                onPrint={(w, opts) => setPrintingCard({ worksheet: w, download: !!opts?.download })}
                onShowArtifact={id => { setArtifactId(id); setSheetOpen(true); }}
              />
            ))}
            {sending && (
              <div className="flex items-center gap-1.5 px-1" style={{ color: 'var(--text-light)' }}>
                {videoStatus && <span role="status" className="text-sm">{videoStatus}</span>}
                <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: 'var(--coral)' }} />
                <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: 'var(--coral)', animationDelay: '150ms' }} />
                <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: 'var(--coral)', animationDelay: '300ms' }} />
              </div>
            )}
            {error && (
              <div className="text-[12.5px] rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: 'var(--red)' }}>{error}</div>
            )}
          </div>

          {brought && !bringing && (
            <p role="status" className="cw-brought"><FileText size={16} aria-hidden="true" />
              <span><strong>{brought.title}</strong> is uploaded. {keptIn(brought, classes)}{' '}
                <Link href={`/assignments/${brought.assignment_id}`} className="cw-link">Open the sheet</Link></span>
            </p>
          )}
          {!source && teacher?.humanities_sources_enabled && supportsHumanities(activeClass) && (fresh || assignment?.content_json?.sources?.length > 0 || context.pending_humanities || messages.at(-1)?.pending === 'humanities_sources') &&
            <HumanitiesComposer key={scope + ':' + (artifactId || 'new')} grade={activeClass.grade_level} subject={activeClass.subject}
              initialActivity={context.pending_humanities?.activity || assignment?.content_json?.humanities_activity}
              replace={!!artifactId && !!assignment?.content_json?.sources?.length} busy={busy}
              onMake={body => sendTurn({ ...body, ...(selectedStandard ? { action: 'from_catalog',
                catalog_standard_id:selectedStandard.row.standard_id, catalog_grade:selectedStandard.grade, no_standards:false } : {}) })} />}
          <form onSubmit={submit} className={`cw-composer${pics.dropping ? ' chat-dropping' : ''}`} {...(source || draft ? {} : pics.drop)}>
            {!source && <>
            {fresh && <label htmlFor="cw-topic" className="cw-topic-label">Topic</label>}
            <PictureTray pics={pics} disabled={busy} />
            <textarea id="cw-topic" ref={composer} aria-label={fresh ? undefined : 'Follow-up message'} value={input}
              aria-describedby={videoEnabled && !draft ? 'cw-video-help' : undefined}
              onChange={e => setInput(e.target.value)} disabled={busy} {...(draft ? {} : pics.paste)}
              onKeyDown={e => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
              }}
              placeholder={draft ? (draft.mode === 'unit' ? 'Five days on ecosystems with food webs, vocabulary cards and a Friday quiz' : 'Teach unit rates with a double number line and guided practice')
                : offerPackage && bundle.mode !== 'off' ? 'Enter a topic or standard, or try “Create a five-day unit on the water cycle”'
                : fresh ? skillTopic || 'A topic, a standard code, or attach a sheet like the one you want'
                : 'Ask a follow-up, say what to change, or attach a sheet'} />
            {videoEnabled && !draft && <p id="cw-video-help" className="text-xs" style={{ color: 'var(--text-mid)' }}>
              Paste a YouTube or NASA SVS link to make a worksheet, slides or a quiz from a video.
            </p>}
            </>}
            {fresh && !draft && teacher && firstTurn && <GenerationCost template={firstTurn.template_id || 'worksheet'}
              label={assessment && !sourceNote ? assessmentLabel(assessment.plan.purpose) : selectedItem?.label || (choice.kind === 'slides' ? 'Slides' : problemSet)} />}
            <div className="cw-composer-foot">
              {draft && <span>{activeClass?.name} · {input.trim().length}/600</span>}
              {fresh && !draft && !sourceNote && !source && <span>{choiceHint(choice, { noStandards, day: onDayNow ? usingDay.dayName : null, studio, selectedCode: selectedStandard?.row.code })}</span>}
              {!source && !draft && <AttachPicture pics={pics} disabled={busy} className="cw-attach" />}
              {!source && !draft && !hasTaughtCodes && <button type="button" className={`cw-none${noStandards ? ' cw-on' : ''}`} aria-pressed={noStandards} disabled={busy}
                title="Make it from your topic and grade alone, with no standard, subject or lesson plans"
                onClick={() => { setSelectedStandard(null); setNoStandards(v => !v); composer.current?.focus(); }}>No standards</button>}
              <button type="submit" className="action-primary cw-submit" disabled={busy || !!draft?.issue || (!source && !(fresh && selectedStandard) && !canSend(input.trim() || skillTopic, pics.pictures)) || (fresh && !firstTurn)}>
                {sending || preparing ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
                {preparing ? 'Planning…' : draft ? 'Preview ' + draft.mode : fresh ? 'Create' : 'Send'}
              </button>
            </div>
          </form>
          {fresh && !source && <div className="cw-starters"><strong>{activeClass ? `Ideas for ${activeClass.name}` : 'Try a topic'}</strong>
            <div>{starters.map(s => <button type="button" key={s} disabled={busy} onClick={() => { setInput(s); composer.current?.focus(); }}>{s}</button>)}</div>
          </div>}
          {fresh && <div className="cw-starters cw-own"><strong>Already have a worksheet or a quiz?</strong>
            <div>
              <button type="button" disabled={busy} onClick={() => setBringing(true)}><Upload size={13} aria-hidden="true" /> Upload my own worksheet</button>
              <span>It keeps its look, and Lulia grades it when you scan the stack.</span>
            </div>
            <div>
              <button type="button" disabled={busy} onClick={() => setFromFile(true)}>
                {driveOn ? <GoogleIcon product="forms" size={16} /> : <FileUp size={13} aria-hidden="true" />}
                {driveOn ? 'Make a Google Form from a file' : 'Bring in a quiz from a file'}
              </button>
              <span>{driveOn ? 'Lulia copies your questions into a Google Form and shows what needs manual grading.' : 'Lulia copies the questions from a PDF or Word file.'}</span>
            </div>
          </div>}
        </section>
        )}
        <aside className="cw-side" aria-label="Threads and worksheet">
          <ThreadRail studio={studio} scope={scope} revision={revision} compact={viewing} activeId={threadId} onSelect={openThread} classes={classes} disabled={busy} />
          <section className="cw-sheet">
            {draft ? <PackageSample grade={activeClass?.grade_level} draft={draft}
              onUse={input.trim() || busy ? null : topic => { setInput(topic); composer.current?.focus(); }} /> :
            <div className="cw-panel cw-preview-strip"><FileText size={24} aria-hidden="true" />
              <div><h2>{!currentArtifact ? 'Preview' : `${isSlides(currentArtifact) ? 'Slides' : currentArtifact.output_template_id === 'teacher_guide' ? 'Teacher guide' : currentArtifact.output_template_id === 'key_terms' ? 'Key terms' : currentArtifact.output_template_id === 'quiz_test' ? assessmentLabel(assignment?.work_order?.assessment_plan?.purpose || currentArtifact.assessment_plan?.purpose) : currentArtifact.output_template_id === 'study_guide' ? 'Study guide' : currentArtifact.output_template_id === 'exit_ticket' ? 'Exit ticket' : problemSet} ${currentArtifact.status !== 'complete' ? 'status' : 'preview'}`}</h2>
                {artifactId ? <button type="button" className="cw-link" aria-expanded={viewing} onClick={() => setSheetOpen(open => !open)}>
                  {previewToggleText(currentArtifact, viewing)}
                </button> : <p>{threadId ? 'Nothing has been made in this thread yet.'
                  : `What you create appears here when it’s ready. Save it to ${driveOn ? 'Google, ' : ''}Word or PowerPoint from there.`}</p>}
              </div>
            </div>
            }
            {statusError && <p role="status" className="cw-panel p-3 text-sm">{statusError}{' '}
              <button type="button" className="cw-link" onClick={() => setStatusRefresh(n => n + 1)}>Check again</button>
            </p>}
            {viewing && assignment?.assignment_id === artifactId && scope === activeClassId && (
              <RememberAnswerSpace key={artifactId} teacherId={teacher?.teacher_id} assignment={assignment} disabled={busy} />
            )}
            {viewing && <ArtifactPane
              artifact={currentArtifact}
              videoEnabled={videoEnabled}
              assignment={assignment && assignment.assignment_id === artifactId ? assignment : null}
              classes={classes}
              threadClassId={threadClassId}
              threadId={threadId}
              onLayoutSave={saveWorksheetLayout}
              sending={busy}
              onRefine={(message, action) => sendTurn(action ? { message, action } : { message })}
              onRememberLook={activeClassId && scope === activeClassId ? (look) => apiFetch('/api/v1/next-week/class-settings', {
                method: 'PUT', body: JSON.stringify({ class_id: activeClassId, print_look: look }),
              }) : null}
              onLook={(look) => sendTurn({ message: look.id === 'fraction_layout' ? look.label : `${look.label} look`, action: 'look', look: look.id })}
              googleTarget={context.google || null}
              googleRun={googleRun}
              onGoogleRan={(nonce) => setGoogleRun((was) => (was?.nonce === nonce ? null : was))}
              classroom={classroom}
              classroomReturnPath={threadId ? `/create?${new URLSearchParams({ thread: threadId, artifact: artifactId })}` : undefined}
              fileTarget={context.file || null}
              onMakeSlidesForGoogle={makeSlidesForGoogle}
              onSend={onSend}
              onCheckStatus={() => setStatusRefresh(n => n + 1)}
              checkingStatus={checkingStatus}
              onCheckKey={onCheckKey}
              onReport={onReport}
              className="cw-artifact"
            />}
          </section>
        </aside>
      </div>

      {fromFile && (
        <FileQuizUpload threadId={threadId} classId={(threadId ? threadClassId : activeClassId) || ''} googleOn={driveOn}
          onClose={() => setFromFile(false)} onTurn={takeFileTurn} />
      )}

      {bringing && (
        <OwnSheetUpload classId={(threadId ? threadClassId : activeClassId) || ''} chooseClass
          onClose={() => setBringing(false)} onDone={setBrought} />
      )}

      {printingCard && (
        <PrintDialog
          title={printingCard.worksheet.title}
          defaultClassId={(threadId ? threadClassId : activeClassId) || ''}
          download={printingCard.download}
          prepare={async (id) => (await worksheetCopyForClass(printingCard.worksheet.activity_id, id)).assignment_id}
          onClose={() => setPrintingCard(null)}
        />
      )}

      {preview && (
        <WorksheetPreviewModal
          worksheet={preview.worksheet}
          url={preview.url}
          variant={preview.variant}
          loading={preview.loading}
          error={preview.error}
          onVariantChange={(v) => onPreview(preview.worksheet, v)}
          onClose={() => setPreview(null)}
          onDownload={(ws, format) => onDownload(ws, format)}
          onPrint={(w, opts) => setPrintingCard({ worksheet: w, download: !!opts?.download })}
          onUse={() => onUse(preview.worksheet)}
          classes={classes}
          classId={(threadId ? threadClassId : activeClassId) || ''}
          onClassChange={() => {}}
          using={busyCard === preview.worksheet.activity_id}
        />
      )}
    </div>
  );
}
