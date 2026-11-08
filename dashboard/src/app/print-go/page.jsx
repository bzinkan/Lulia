'use client';
import { useState, useEffect, useMemo, useRef } from 'react';
import Link from 'next/link';
import { Loader2, Printer, Sparkles, CheckCircle, ExternalLink, Plus } from 'lucide-react';
import { apiFetch, pollAssignmentUntilDone } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { worksheetVariantsFor } from '@/lib/plannerVariants';
import WorksheetCard from '@/components/worksheets/WorksheetCard';
import WorksheetPreviewModal from '@/components/worksheets/WorksheetPreviewModal';
import {
  TYPE_ORDER,
  downloadWorksheet,
  friendlyError,
  libraryHrefForStandard,
  listWorksheets,
  normalizeGrade,
  normalizeStandardCode,
  openInNewTab,
  previewWorksheet,
  useWorksheetInClass,
  useWorksheetLibraryEnabled,
} from '@/lib/worksheetLibrary';

// Library first, generation second (docs/WORKSHEET_LIBRARY_PLAN.md, Phase 2):
// once the topic resolves to standard codes, the matching ready-made sheets are
// offered above the Generate button. Generate stays one click away.
const READY_MADE_LIMIT = 6;
const READY_MADE_MAX_CODES = 3;

export default function PrintAndGoPage() {
  const { activeClassId, classes } = useClassContext();
  const activeClass = classes.find(c => c.class_id === activeClassId);
  const groups = worksheetVariantsFor(activeClass?.subject || '');
  const libraryOn = useWorksheetLibraryEnabled();

  const [template, setTemplate] = useState('worksheet');
  const [topic, setTopic] = useState('');
  const [questionCount, setQuestionCount] = useState(10);
  const [matched, setMatched] = useState([]);
  const [matching, setMatching] = useState(false);
  const [matchMethod, setMatchMethod] = useState(null);
  const [generating, setGenerating] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const debounceRef = useRef(null);

  // Ready-made strip state
  const [readyMade, setReadyMade] = useState({ loading: false, groups: [] }); // groups: [{ code, items }]
  const [preview, setPreview] = useState(null); // { worksheet, variant, url, loading, error }
  const [libClassId, setLibClassId] = useState('');
  const [using, setUsing] = useState(null);
  const [libMessage, setLibMessage] = useState(null); // { text, assignmentId }
  const [libError, setLibError] = useState(null);
  const readyReq = useRef(0);

  useEffect(() => {
    if (!topic.trim() || topic.trim().length < 3) {
      setMatched([]); setMatchMethod(null); return;
    }
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      setMatching(true);
      try {
        const params = new URLSearchParams({ topic, limit: '3' });
        if (activeClass?.subject) params.set('subject', activeClass.subject);
        if (activeClass?.grade_level) params.set('grade', activeClass.grade_level);
        if (activeClass?.state_code) params.set('state_code', activeClass.state_code);
        const data = await apiFetch(`/api/v1/standards/match?${params.toString()}`);
        // The matcher dedupes by code server-side; this guard only keeps the chips unique if that regresses.
        const seenCodes = new Set();
        setMatched((data.matches || []).filter(m => m?.code && !seenCodes.has(m.code) && seenCodes.add(m.code)));
        setMatchMethod(data.method);
      } catch (e) { setMatched([]); }
      finally { setMatching(false); }
    }, 350);
    return () => { if (debounceRef.current) clearTimeout(debounceRef.current); };
  }, [topic, activeClass?.subject, activeClass?.grade_level, activeClass?.state_code]);

  useEffect(() => {
    if (activeClassId) setLibClassId(activeClassId);
  }, [activeClassId]);

  // Codes the teacher kept (not struck through), in match order.
  const includedCodes = useMemo(() => matched.filter(m => !m._excluded).map(m => m.code), [matched]);
  const codesKey = includedCodes.join('|');
  const topicRef = useRef('');
  topicRef.current = topic;

  // Library lookup, run once the standards match has settled (and again when the
  // teacher strikes a code): one request per kept code plus one teacher-language
  // search on the topic itself, deduped. The topic search is the safety net — the
  // code matcher ranks ties across 50 state frameworks and does not always surface
  // the code the library uses.
  useEffect(() => {
    const currentTopic = topicRef.current.trim();
    if (!libraryOn || matching || currentTopic.length < 3) {
      if (!matching) setReadyMade({ loading: false, groups: [] });
      return undefined;
    }
    const req = ++readyReq.current;
    setReadyMade(r => ({ ...r, loading: true }));
    const grade = normalizeGrade(activeClass?.grade_level);
    const subject = activeClass?.subject || '';
    const lookups = includedCodes.slice(0, READY_MADE_MAX_CODES).map(code =>
      listWorksheets({ standard_code: code, grade_level: grade, limit: READY_MADE_LIMIT })
        .then(res => ({ code, label: normalizeStandardCode(code), items: res?.worksheets || [] }))
        .catch(() => ({ code, label: normalizeStandardCode(code), items: [] }))
    );
    lookups.push(
      listWorksheets({ q: currentTopic, grade_level: grade, subject, limit: READY_MADE_LIMIT })
        .then(res => ({ code: null, label: `“${currentTopic}”`, items: res?.worksheets || [] }))
        .catch(() => ({ code: null, label: `“${currentTopic}”`, items: [] }))
    );
    Promise.all(lookups).then(found => {
      if (req !== readyReq.current) return; // a newer topic superseded this lookup
      const seen = new Set();
      const typeRank = w => { const i = TYPE_ORDER.indexOf(w.activity_type); return i < 0 ? TYPE_ORDER.length : i; };
      const deduped = found
        .map(g => ({
          ...g,
          // lesson -> review -> quiz -> unit test, so the quick single-sheet picks lead
          items: g.items
            .filter(w => {
              if (seen.has(w.activity_id)) return false;
              seen.add(w.activity_id);
              return true;
            })
            .sort((a, b) => typeRank(a) - typeRank(b)),
        }))
        .filter(g => g.items.length > 0);
      setReadyMade({ loading: false, groups: deduped });
    });
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [libraryOn, matching, codesKey, activeClass?.grade_level, activeClass?.subject]);

  function toggleMatched(code) {
    setMatched(prev => prev.map(m => m.code === code ? { ...m, _excluded: !m._excluded } : m));
  }

  async function handleGenerate() {
    if (!topic.trim()) { setError('Topic is required.'); return; }
    setGenerating(true); setError(null);
    try {
      const standards_ids = matched.filter(m => !m._excluded).map(m => m.code);
      const started = await apiFetch('/api/v1/assignments/generate', {
        method: 'POST',
        body: JSON.stringify({
          work_order_id: `PG-${Date.now()}`,
          class_id: activeClass?.class_id,
          teacher_id: activeClass?.teacher_id,
          subject: activeClass?.subject || 'General',
          grade_level: activeClass?.grade_level || '4',
          output_template_id: template,
          design_theme: activeClass?.design_theme || 'retro_earth',
          question_count: questionCount,
          standards_ids,
          difficulty_distribution: { easy: 3, medium: 4, hard: 3 },
          has_kb_coverage: true,
          topic,             // the crew generates about this (topic_hint kept for older APIs)
          topic_hint: topic,
        }),
      });
      const data = (started?.assignment_id && started?.status === 'generating')
        ? await pollAssignmentUntilDone(started.assignment_id)
        : started;
      setResult(data);
    } catch (e) { setError(e.message); }
    finally { setGenerating(false); }
  }

  function reset() {
    setResult(null); setTopic(''); setMatched([]); setError(null);
    setLibMessage(null); setLibError(null); setPreview(null);
  }

  // --- Ready-made actions (same behaviour as the library page) ---
  async function openPreview(worksheet, variant = 'student') {
    setLibMessage(null);
    setPreview({ worksheet, variant, url: null, loading: true, error: null });
    try {
      const res = await previewWorksheet(worksheet.activity_id, variant);
      setPreview(p => (p && p.worksheet.activity_id === worksheet.activity_id ? { ...p, url: res.url, loading: false } : p));
    } catch (e) {
      setPreview(p => (p ? { ...p, loading: false, error: friendlyError(e, 'Could not load the preview.') } : p));
    }
  }

  async function download(worksheet, format) {
    setLibError(null);
    try {
      await openInNewTab(async () => (await downloadWorksheet(worksheet.activity_id, format)).url);
    } catch (e) {
      setLibError(friendlyError(e, 'Could not prepare the download.'));
    }
  }

  async function useSheet(worksheet) {
    setUsing(worksheet.activity_id);
    setLibMessage(null);
    setLibError(null);
    try {
      const res = await useWorksheetInClass(worksheet.activity_id, { classId: libClassId || null });
      const target = libClassId ? (classes.find(c => c.class_id === libClassId)?.name || 'the class') : 'your assignments';
      setLibMessage({ text: `Added "${res.title}" to ${target}. No credits used.`, assignmentId: res.assignment_id });
    } catch (e) {
      setLibError(friendlyError(e, 'Could not add the worksheet.'));
    } finally {
      setUsing(null);
    }
  }

  const readyCodes = readyMade.groups.filter(g => g.code).map(g => g.code);
  const readyTitle = readyMade.groups.length
    ? readyMade.groups.map(g => g.label).join(', ')
    : (includedCodes.length ? includedCodes.slice(0, READY_MADE_MAX_CODES).map(normalizeStandardCode).join(', ') : `“${topic.trim()}”`);
  const readyCount = readyMade.groups.reduce((n, g) => n + g.items.length, 0);
  const showReadyMade = libraryOn && !matching && topic.trim().length >= 3 && (readyMade.loading || readyMade.groups.length > 0);
  const browseHref = readyCodes[0]
    ? libraryHrefForStandard(readyCodes[0], { gradeLevel: activeClass?.grade_level })
    : `/library/worksheets?${new URLSearchParams({ q: topic.trim(), ...(activeClass?.grade_level ? { grade_level: normalizeGrade(activeClass.grade_level) } : {}) }).toString()}`;

  return (
    <div className="max-w-[720px] mx-auto">
      {/* Header */}
      <div className="flex items-center gap-3 mb-2">
        <div
          className="w-12 h-12 rounded-[14px] flex items-center justify-center"
          style={{ background: 'linear-gradient(135deg, var(--coral), var(--coral-light))', boxShadow: '0 4px 14px rgba(216, 108, 82, 0.3)' }}
        >
          <Printer className="w-6 h-6 text-white" strokeWidth={2.5} />
        </div>
        <div>
          <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>
            Print &amp; Go
          </h1>
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
            One worksheet, one minute. No planning required.
          </p>
        </div>
      </div>

      {/* Class context bar */}
      {activeClass && (
        <div className="rounded-card p-3 mb-5 flex items-center justify-between"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
          <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
            Generating for <strong style={{ color: 'var(--text-dark)' }}>{activeClass.name}</strong>
            {' '}· Grade {activeClass.grade_level} {activeClass.subject}
          </span>
          <Link href="/planner" className="text-[11px] font-semibold" style={{ color: 'var(--coral)' }}>
            Need a full week? Use Planner →
          </Link>
        </div>
      )}

      {!result ? (
        <div className="rounded-card p-6 space-y-5"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          {/* Template */}
          <div>
            <label className="block text-[13px] font-bold mb-2" style={{ color: 'var(--text-dark)' }}>
              What kind?
            </label>
            <select value={template} onChange={e => setTemplate(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl text-[14px]"
              style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
              {groups.map(g => (
                <optgroup key={g.group} label={g.group}>
                  {g.items.map(i => <option key={i.id} value={i.id}>{i.label}</option>)}
                </optgroup>
              ))}
            </select>
          </div>

          {/* Topic */}
          <div>
            <label className="block text-[13px] font-bold mb-2" style={{ color: 'var(--text-dark)' }}>
              What's it about?
            </label>
            <input value={topic} onChange={e => setTopic(e.target.value)} autoFocus
              placeholder="e.g. Multiplication facts 6×7 to 9×9"
              className="w-full px-3 py-2.5 rounded-xl text-[14px]"
              style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />

            {(matching || matched.length > 0 || (!matching && topic.trim().length >= 3 && matched.length === 0)) && (
              <div className="mt-3 flex items-center gap-2 flex-wrap">
                {matching && (
                  <span className="text-[11px] flex items-center gap-1" style={{ color: 'var(--text-light)' }}>
                    <Loader2 className="w-3 h-3 animate-spin" /> Matching standards…
                  </span>
                )}
                {!matching && matched.length === 0 && topic.trim().length >= 3 && (
                  <span className="text-[11px]" style={{ color: 'var(--text-light)' }}>
                    No matching standards — assignment will generate without alignment.
                  </span>
                )}
                {matched.map(m => (
                  <button key={m.code} onClick={() => toggleMatched(m.code)} title={m.description}
                    className="text-[11px] px-2.5 py-1 rounded-full font-semibold flex items-center gap-1.5"
                    style={{
                      background: m._excluded ? 'var(--cream)' : 'rgba(216,108,82,0.12)',
                      color: m._excluded ? 'var(--text-light)' : 'var(--coral)',
                      border: `1px solid ${m._excluded ? 'var(--border)' : 'var(--coral)'}`,
                      textDecoration: m._excluded ? 'line-through' : 'none',
                      cursor: 'pointer',
                    }}>
                    {!m._excluded && <CheckCircle className="w-3 h-3" />}
                    {m.code}
                  </button>
                ))}
                {matched.length > 0 && matchMethod === 'haiku' && (
                  <span className="text-[10px] flex items-center gap-1 px-2 py-0.5 rounded-full"
                    style={{ background: 'rgba(107,160,138,0.1)', color: 'var(--sage)' }}>
                    <Sparkles className="w-2.5 h-2.5" /> AI-matched
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Question count */}
          <div>
            <label className="block text-[13px] font-bold mb-2" style={{ color: 'var(--text-dark)' }}>
              How many questions?
            </label>
            <input type="number" min="1" max="50" value={questionCount}
              onChange={e => setQuestionCount(parseInt(e.target.value) || 10)}
              className="w-full px-3 py-2.5 rounded-xl text-[14px]"
              style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
          </div>

          {/* Ready-made for {code} — library first, generation second */}
          {showReadyMade && (
            <section
              className="rounded-xl p-4"
              style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}
              aria-label={`Ready-made worksheets for ${readyTitle}`}
            >
              <div className="flex items-start justify-between gap-3 mb-3">
                <div className="min-w-0">
                  <h2 className="font-serif text-[18px] leading-tight flex items-center gap-2" style={{ color: 'var(--text-dark)' }}>
                    <Sparkles className="w-4 h-4 shrink-0" style={{ color: 'var(--mustard)' }} />
                    <span className="truncate">Ready-made for {readyTitle}</span>
                  </h2>
                  <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
                    {readyMade.loading
                      ? 'Checking the library…'
                      : `${readyCount} hand-built sheet${readyCount === 1 ? '' : 's'} ${readyCodes.length ? 'aligned to this standard' : 'on this topic'}. Preview or add one to your class — no credits. Or generate a fresh one below.`}
                  </p>
                </div>
                <Link
                  href={browseHref}
                  className="text-[11.5px] font-bold whitespace-nowrap"
                  style={{ color: 'var(--teal)' }}
                >
                  Browse library →
                </Link>
              </div>

              {readyMade.loading ? (
                <div className="flex items-center gap-2 py-3 text-[12.5px] font-bold" style={{ color: 'var(--text-light)' }}>
                  <Loader2 className="w-4 h-4 animate-spin" /> Finding ready-made worksheets…
                </div>
              ) : (
                <div className="space-y-3">
                  {readyMade.groups.map(group => (
                    <div key={group.code || 'topic'}>
                      {readyMade.groups.length > 1 && (
                        <p className="text-[11px] font-extrabold uppercase tracking-wider mb-1.5" style={{ color: 'var(--text-light)' }}>
                          {group.code ? group.label : `Also matching ${group.label}`}
                        </p>
                      )}
                      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                        {group.items.map(ws => (
                          <WorksheetCard
                            key={ws.activity_id}
                            compact
                            worksheet={ws}
                            onPreview={w => openPreview(w, 'student')}
                            onDownload={download}
                            onUse={useSheet}
                            busy={using === ws.activity_id}
                          />
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {(libMessage || libError) && (
                <div
                  className="mt-3 rounded-xl px-3 py-2 text-[12.5px] font-bold flex flex-wrap items-center gap-2"
                  style={{
                    background: libError ? 'var(--red-bg)' : 'var(--green-bg)',
                    color: libError ? 'var(--red)' : 'var(--green-text)',
                    border: '1px solid var(--border)',
                  }}
                >
                  {libError ? libError : (
                    <>
                      <CheckCircle className="w-4 h-4 shrink-0" />
                      <span>{libMessage.text}</span>
                      {libMessage.assignmentId && (
                        <Link href={`/assignments/${libMessage.assignmentId}`} className="ml-auto flex items-center gap-1 underline">
                          <ExternalLink className="w-3.5 h-3.5" /> Open assignment
                        </Link>
                      )}
                    </>
                  )}
                </div>
              )}
            </section>
          )}

          {error && (
            <div className="p-3 rounded-xl text-[13px]"
              style={{ background: 'rgba(239,68,68,0.08)', border: '1px solid #EF4444', color: '#EF4444' }}>
              {error}
            </div>
          )}

          {/* Generate */}
          <button onClick={handleGenerate} disabled={generating || !topic.trim()}
            className="w-full py-3 rounded-xl text-[15px] font-bold text-white flex items-center justify-center gap-2 disabled:opacity-50"
            style={{ background: 'var(--coral)', boxShadow: '0 4px 14px rgba(216, 108, 82, 0.3)' }}>
            {generating
              ? <><Loader2 className="w-5 h-5 animate-spin" /> Generating…</>
              : <><Printer className="w-5 h-5" /> Generate &amp; Print</>}
          </button>
        </div>
      ) : (
        // Success state
        <div className="rounded-card p-8 text-center"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="w-16 h-16 rounded-full mx-auto mb-4 flex items-center justify-center"
            style={{ background: 'rgba(22,163,74,0.12)' }}>
            <CheckCircle className="w-8 h-8" style={{ color: '#16A34A' }} />
          </div>
          <h2 className="font-serif text-[22px] mb-1" style={{ color: 'var(--text-dark)' }}>
            {result.title || 'Assignment ready!'}
          </h2>
          <p className="text-[13px] mb-5" style={{ color: 'var(--text-mid)' }}>
            Your {template.replace(/_/g, ' ')} is generated and ready to print or assign.
          </p>
          <div className="flex gap-2 justify-center">
            <Link href={`/assignments/${result.assignment_id}`}
              className="px-5 py-2.5 rounded-xl text-[13px] font-semibold text-white flex items-center gap-2"
              style={{ background: 'var(--coral)' }}>
              <ExternalLink className="w-4 h-4" /> Open Assignment
            </Link>
            <button onClick={reset}
              className="px-5 py-2.5 rounded-xl text-[13px] font-semibold flex items-center gap-2"
              style={{ color: 'var(--text-mid)', border: '1px solid var(--border)', background: 'var(--warm-card)' }}>
              <Plus className="w-4 h-4" /> Make Another
            </button>
          </div>
        </div>
      )}

      {preview && (
        <WorksheetPreviewModal
          worksheet={preview.worksheet}
          url={preview.url}
          variant={preview.variant}
          loading={preview.loading}
          error={preview.error}
          onVariantChange={v => openPreview(preview.worksheet, v)}
          onClose={() => setPreview(null)}
          onDownload={download}
          onUse={useSheet}
          classes={classes}
          classId={libClassId}
          onClassChange={setLibClassId}
          using={using === preview.worksheet.activity_id}
          message={libMessage?.text}
        />
      )}
    </div>
  );
}
