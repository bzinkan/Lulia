'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Send, Loader2, Sparkles } from 'lucide-react';
import { useClassContext } from '@/components/ClassContext';
import { apiFetch } from '@/lib/api';
import { previewWorksheet, downloadWorksheet, openInNewTab, friendlyError, worksheetCopyForClass } from '@/lib/worksheetLibrary';
import WorksheetPreviewModal from '@/components/worksheets/WorksheetPreviewModal';
import ThreadRail from '@/components/create/ThreadRail';
import TurnMessage from '@/components/create/TurnMessage';
import ArtifactPane, { STAGES } from '@/components/create/ArtifactPane';
import PrintDialog from '@/components/PrintDialog';

const LAST_THREAD_KEY = 'lulia.create.thread';

// Mirrors tools/trust.trust_summary for the rows the page polls itself.
function trustFrom(a) {
  const qa = a.qa_report || {};
  const key = qa.key_check;
  const score = qa.score;
  const hasScore = score !== null && score !== undefined;
  const problems = key?.problems?.length || 0;
  const source = a.file_paths?.source;
  const drawn = source === 'diagram_library';   // a Label the Diagram activity
  let label;
  if (drawn) label = "Answers are the drawing's own labels";
  else if (key) label = `Answer key checked${problems ? ` · ${problems} to look at` : ''}`;
  else if (hasScore) label = `Quality ${Math.round(score)} · key checked by the judge`;
  else if (source === 'worksheet_library') label = `From the Worksheet Library${a.content_json ? '' : ' · fixed copy'}`;
  else label = 'Key not checked yet';
  return {
    qa_score: hasScore ? Math.round(score) : null,
    key_checked: !!key || hasScore || drawn,
    key_problems: problems,
    can_check: !!a.content_json,
    source,
    label,
  };
}
const STARTERS = [
  'Comparing fractions with unlike denominators',
  'Main idea and supporting details',
  'What plants need to grow',
  'Exit ticket on telling time to the minute',
];

/**
 * Create (chat-first Phase 2): the launch front door. Thread on the left,
 * artifact on the right. Every reply is a thing: matched standards, shelf
 * cards, a "make a fresh worksheet" button, or the sheet itself. Edits go
 * through the Phase 1 refine; generation through the durable crew, with the
 * stage shown while it runs. Works without a class: the first reply asks
 * grade and subject and offers to save them as one.
 */
export default function CreatePage() {
  const { classes, activeClassId, setActiveClassId, refreshClasses } = useClassContext();
  const [threads, setThreads] = useState([]);
  const [threadId, setThreadId] = useState(null);
  const [threadTitle, setThreadTitle] = useState(null);
  const [threadClassId, setThreadClassId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [context, setContext] = useState({});
  const [artifacts, setArtifacts] = useState({});
  const [artifactId, setArtifactId] = useState(null);
  const [assignment, setAssignment] = useState(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [busyCard, setBusyCard] = useState(null);
  const [error, setError] = useState(null);
  const [preview, setPreview] = useState(null);
  const [printingCard, setPrintingCard] = useState(null); // a shelf card in the Print dialog
  const listRef = useRef(null);
  const startedFromStandard = useRef(false);

  const loadThreads = useCallback(async () => {
    try {
      const r = await apiFetch('/api/v1/create/threads');
      setThreads(r.threads || []);
    } catch { /* rail is a convenience */ }
  }, []);

  const resetThread = useCallback(() => {
    setThreadId(null); setThreadTitle(null); setThreadClassId(null);
    setMessages([]); setContext({}); setArtifacts({}); setArtifactId(null); setAssignment(null);
    setError(null);
    try { window.localStorage.removeItem(LAST_THREAD_KEY); } catch { /* ignore */ }
  }, []);

  // `quiet` is for the restore on load: a remembered thread that is gone (or
  // belongs to whoever used this browser before) just starts fresh, no banner.
  const openThread = useCallback(async (id, { quiet = false } = {}) => {
    setError(null);
    try {
      const t = await apiFetch(`/api/v1/create/threads/${id}`);
      setThreadId(t.thread_id); setThreadTitle(t.title); setThreadClassId(t.class_id);
      setMessages(t.messages || []); setContext(t.context || {}); setArtifacts(t.artifacts || {});
      const ids = t.artifact_ids || [];
      setArtifactId(t.context?.artifact_id || ids[ids.length - 1] || null);
      setAssignment(null);
      try { window.localStorage.setItem(LAST_THREAD_KEY, t.thread_id); } catch { /* ignore */ }
    } catch (e) {
      resetThread();
      if (!quiet) setError(friendlyError(e, 'Could not open that thread.'));
    }
  }, [resetThread]);

  useEffect(() => {
    loadThreads();
    // "Make a sheet" on the Curriculum page opens a new thread on that standard, once.
    const query = new URLSearchParams(window.location.search);
    const standard = query.get('standard');
    const classId = query.get('class');
    if (standard && classId && !startedFromStandard.current) {
      startedFromStandard.current = true;
      window.history.replaceState(null, '', '/create');
      resetThread();
      sendTurn({ thread_id: null, class_id: classId, artifact_id: null, action: 'from_standard', standard_code: standard });
      return;
    }
    if (startedFromStandard.current) return;
    let last = null;
    try { last = window.localStorage.getItem(LAST_THREAD_KEY); } catch { /* ignore */ }
    if (last) openThread(last, { quiet: true });
  }, [loadThreads, openThread, resetThread]); // eslint-disable-line react-hooks/exhaustive-deps

  // Keep the newest turn in view.
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, sending]);

  // The sheet on screen: poll every 2 s while it generates, fetch the stored
  // copy once it is complete.
  useEffect(() => {
    if (!artifactId) { setAssignment(null); return undefined; }
    const current = artifacts[artifactId];
    let cancelled = false;
    async function fetchAssignment() {
      try {
        const a = await apiFetch(`/api/v1/assignments/${artifactId}`);
        if (cancelled) return;
        setArtifacts((prev) => ({
          ...prev,
          [artifactId]: {
            ...(prev[artifactId] || {}),
            assignment_id: artifactId,
            title: a.title, status: a.status, stage: a.stage,
            stage_label: STAGES.find((s) => s.id === a.stage)?.label || null,
            output_template_id: a.output_template_id,
            template_label: prev[artifactId]?.template_label || a.output_template_id?.replace(/_/g, ' '),
            version: a.version, question_count: a.question_count, class_id: a.class_id, error: a.error,
            activity_url: a.file_paths?.activity_url || prev[artifactId]?.activity_url || null,
            slide_count: a.content_json?.deck?.slide_count || prev[artifactId]?.slide_count || null,
            editable: !!a.content_json,
            trust: a.status === 'complete' ? trustFrom(a) : prev[artifactId]?.trust,
          },
        }));
        if (a.status === 'complete') setAssignment(a);
        return a.status;
      } catch (e) {
        if (!cancelled) setError(friendlyError(e, 'Could not load the sheet.'));
        return 'failed';
      }
    }
    if (current?.status === 'generating') {
      let timer = null;
      const tick = async () => {
        const status = await fetchAssignment();
        if (!cancelled && status === 'generating') timer = setTimeout(tick, 2000);
      };
      timer = setTimeout(tick, 2000);
      return () => { cancelled = true; if (timer) clearTimeout(timer); };
    }
    if (current?.status === 'complete' || !current) fetchAssignment();
    return () => { cancelled = true; };
  }, [artifactId, artifacts[artifactId]?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  async function sendTurn(body) {
    if (sending) return;
    setSending(true); setError(null);
    if (body.message) setMessages((prev) => [...prev, { id: `local-${Date.now()}`, role: 'teacher', text: body.message }]);
    try {
      const r = await apiFetch('/api/v1/create/turns', {
        method: 'POST',
        body: JSON.stringify({
          thread_id: threadId, class_id: threadClassId || activeClassId || null,
          artifact_id: artifactId || null,   // edits apply to the sheet on screen, not just the latest
          ...body,
        }),
      });
      setThreadId(r.thread_id); setThreadTitle(r.title); setThreadClassId(r.class_id);
      setContext(r.context || {});
      setArtifacts((prev) => ({ ...prev, ...(r.artifacts || {}) }));
      setMessages((prev) => [...prev, r.message]);
      if (r.message?.artifact_id) setArtifactId(r.message.artifact_id);
      if (r.message?.kind === 'save_class' && r.class_id) {
        await refreshClasses?.();
        setActiveClassId?.(r.class_id);
      }
      try { window.localStorage.setItem(LAST_THREAD_KEY, r.thread_id); } catch { /* ignore */ }
      loadThreads();
    } catch (e) {
      setError(friendlyError(e, 'That turn did not go through.'));
    } finally {
      setSending(false);
    }
  }

  function submit(e) {
    e?.preventDefault?.();
    const text = input.trim();
    if (!text) return;
    setInput('');
    sendTurn({ message: text });
  }

  async function onAction(action) {
    if (action.type === 'make') {
      return sendTurn({ action: 'make', template_id: action.template_id, shaped_like: action.shaped_like || undefined });
    }
    if (action.type === 'save_class') return sendTurn({ action: 'save_class' });
    // Label the Diagram (Phase 49): the online activity for a library drawing.
    if (action.type === 'diagram_activity') {
      return sendTurn({ action: 'diagram_activity', diagram_id: action.diagram_id, parts: action.parts || undefined });
    }
    return undefined;
  }

  // Trust (Phase 4): the answer key is Haiku-checked before the first print of a
  // sheet nobody has checked yet (a shelf copy, say); the verdict sticks to the row.
  async function onCheckKey(assignmentId) {
    const r = await apiFetch(`/api/v1/assignments/${assignmentId}/check-key`, { method: 'POST' });
    if (r?.trust) {
      setArtifacts((prev) => ({ ...prev, [assignmentId]: { ...(prev[assignmentId] || {}), trust: r.trust } }));
    }
    return r?.trust || null;
  }

  async function onReport(assignmentId, message, questionNumber) {
    return apiFetch(`/api/v1/assignments/${assignmentId}/report`, {
      method: 'POST',
      body: JSON.stringify({ message, question_number: questionNumber || null }),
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

  async function onSend(classId) {
    if (!threadId || !artifactId) return;
    setSending(true); setError(null);
    try {
      const r = await apiFetch(`/api/v1/create/threads/${threadId}/send`, {
        method: 'POST', body: JSON.stringify({ assignment_id: artifactId, class_id: classId }),
      });
      if (r?.artifact) setArtifacts((prev) => ({ ...prev, [artifactId]: { ...(prev[artifactId] || {}), ...r.artifact } }));
      setMessages((prev) => [...prev, { id: `local-${Date.now()}`, role: 'lulia', kind: 'info', text: `Filed under ${r.class_name}.` }]);
    } catch (e) {
      setError(friendlyError(e, 'Could not send that to the class.'));
    } finally {
      setSending(false);
    }
  }

  const currentArtifact = artifactId ? artifacts[artifactId] : null;
  const classLabel = context.class_name || (context.grade && context.subject ? `Grade ${context.grade} ${context.subject}` : null);
  const paneHeight = 'calc(100vh - 150px)';

  return (
    <div className="flex flex-col lg:flex-row gap-4" style={{ minHeight: 480 }}>
      <ThreadRail
        threads={threads}
        activeId={threadId}
        onSelect={openThread}
        onNew={resetThread}
        className="lg:w-[220px] lg:shrink-0 max-h-[200px] lg:max-h-none"
      />

      <section
        className="flex-1 min-w-0 rounded-card flex flex-col overflow-hidden"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', height: paneHeight, minHeight: 480 }}
      >
        <div className="flex items-center gap-2 px-4 py-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
          <Sparkles className="w-4 h-4" style={{ color: 'var(--coral)' }} />
          <h1 className="font-serif text-[18px] truncate" style={{ color: 'var(--text-dark)' }}>
            {threadTitle || 'What are you teaching?'}
          </h1>
          {classLabel && (
            <span className="ml-auto text-[11px] font-bold px-2 py-0.5 rounded-full shrink-0" style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
              {classLabel}
            </span>
          )}
        </div>

        <div ref={listRef} className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-3">
          {messages.length === 0 && (
            <div className="my-auto text-center">
              <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>Tell me the topic. I bring the sheet.</h2>
              <p className="text-[13px] mt-1 mb-4" style={{ color: 'var(--text-mid)' }}>
                A skill, a standard code, or what you said in class today. Ready-made sheets first; a fresh one on request.
              </p>
              <div className="flex flex-wrap justify-center gap-2">
                {STARTERS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => sendTurn({ message: s })}
                    className="px-3 py-1.5 rounded-full text-[12.5px] font-bold"
                    style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <TurnMessage
              key={m.id}
              message={m}
              artifacts={artifacts}
              selectedArtifactId={artifactId}
              busy={busyCard || (sending ? 'turn' : null)}
              onAction={onAction}
              onPreview={onPreview}
              onUse={onUse}
              onDownload={onDownload}
              onPrint={(w, opts) => setPrintingCard({ worksheet: w, download: !!opts?.download })}
              onShowArtifact={setArtifactId}
            />
          ))}
          {sending && (
            <div className="flex items-center gap-1.5 px-1" style={{ color: 'var(--text-light)' }}>
              <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: 'var(--coral)' }} />
              <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: 'var(--coral)', animationDelay: '150ms' }} />
              <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: 'var(--coral)', animationDelay: '300ms' }} />
            </div>
          )}
          {error && (
            <div className="text-[12.5px] rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: 'var(--red)' }}>{error}</div>
          )}
        </div>

        <form onSubmit={submit} className="flex items-center gap-2 px-3 py-2.5" style={{ borderTop: '1px solid var(--border)' }}>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={currentArtifact?.status === 'complete' ? 'Say what to change, or start a new topic' : 'e.g. comparing fractions · 4.NF.A.2 · exit ticket on telling time'}
            disabled={sending}
            className="flex-1 rounded-xl px-3 py-2.5 text-[13.5px] outline-none"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-[13px] font-extrabold text-white disabled:opacity-50"
            style={{ background: 'var(--coral)', boxShadow: '0 4px 14px rgba(216,108,82,0.3)' }}
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />} Send
          </button>
        </form>
      </section>

      <ArtifactPane
        artifact={currentArtifact}
        assignment={assignment && assignment.assignment_id === artifactId ? assignment : null}
        classes={classes}
        threadClassId={threadClassId}
        sending={sending}
        onRefine={(message, action) => sendTurn(action ? { message, action } : { message })}
        onLook={(look) => sendTurn({ message: `${look.label} look`, action: 'look', look: look.id })}
        onSend={onSend}
        onCheckKey={onCheckKey}
        onReport={onReport}
        className="lg:w-[46%] lg:shrink-0"
        style={{ height: paneHeight }}
      />

      {printingCard && (
        <PrintDialog
          title={printingCard.worksheet.title}
          defaultClassId={threadClassId || activeClassId || ''}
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
          classId={threadClassId || activeClassId || ''}
          onClassChange={() => {}}
          using={busyCard === preview.worksheet.activity_id}
        />
      )}
    </div>
  );
}
