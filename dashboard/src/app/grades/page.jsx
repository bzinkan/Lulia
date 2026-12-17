'use client';
import GoogleIcon from '@/components/GoogleIcon';
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { CheckCircle, AlertTriangle, ArrowRight, Camera, ChevronDown, ChevronRight, Clock, Loader2, Play } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { questionReviewHref } from '@/lib/sameAnswer.mjs';
import { plainError } from '@/lib/plainError.mjs';
import { loadGoogleProviders } from '@/lib/googleIntegrations';
import { useClassContext } from '@/components/ClassContext';
import { useLulia } from '@/components/lulia/LuliaContext';
import ClassroomAlerts from '@/components/grading/ClassroomAlerts';
import Gradebook from '@/components/gradebook/Gradebook';
import ClassSummary from '@/components/grading/ClassSummary';
import { gradesView } from '@/lib/gradebook.mjs';
import { isWaiting, lowScore, rowReason, sheetsOf, startReviewing } from '@/lib/reviewQueue.mjs';

// A grade is a draft until the teacher approves it. Review is where drafts are checked
// and approved; the Gradebook (Phase 89) shows every student against every sheet. Grades
// opens on the Gradebook; a link that means "approve these" asks for ?view=review.
// Review lists a card a sheet, its papers in the order its queue walks them, and Start reviewing
// opens the head of that queue (Phase 191).
const METHODS = { scan_batch: 'Scan', classroom_slides: 'Classroom', digital: 'Online', manual: 'Typed in' };
const TABS = [
  { id: 'review', label: 'Waiting', shows: isWaiting },
  { id: 'approved', label: 'Approved', shows: (s) => s.review_state === 'approved' },
  { id: 'all', label: 'All', shows: () => true },
];
// An older link may name the list of papers ready to approve: those are waiting too.
const TAB_OF = { review: 'review', ready: 'review', approved: 'approved', all: 'all' };

function dayOf(ms) {
  return ms ? new Date(ms).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '';
}

function plural(n, one, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

function GradesInner() {
  const params = useSearchParams();
  const router = useRouter();
  const { activeClassId, classes } = useClassContext();
  const lulia = useLulia();
  const classroomAlerts = lulia?.today?.classroom_alerts;
  const activeClass = (classes || []).find(c => c.class_id === activeClassId);
  const tab = TAB_OF[params.get('filter')] || 'review';
  const view = gradesView(params);
  const summaryId = view === 'review' ? params.get('summary') : null;
  const listRequest = useRef(0);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [approving, setApproving] = useState(null);   // the key of the sheet being approved
  const [notice, setNotice] = useState(null);      // { text, bad }
  const [loadError, setLoadError] = useState(null);
  const [classroom, setClassroom] = useState(false);
  const [opened, setOpened] = useState({});        // sheet key -> shown or folded, as the teacher left it

  useEffect(() => {
    loadGoogleProviders().then((p) => setClassroom(Boolean(p.classroom?.enabled && p.drive?.enabled)));
  }, []);

  const load = useCallback(async () => {
    if (!activeClassId) return;
    const request = ++listRequest.current;
    setLoading(true); setLoadError(null);
    try {
      const all = await apiFetch(`/api/v1/submissions?limit=500&class_id=${encodeURIComponent(activeClassId)}`);
      if (request === listRequest.current) setItems(all.submissions || []);
    } catch (e) {
      // A list that could not be read is not an empty list: never say there is nothing waiting (Phase 141).
      if (request !== listRequest.current) return;
      console.error(e);
      setItems([]);
      setLoadError(plainError(e, "Lulia couldn't load this class's papers. Nothing was changed."));
    }
    finally { if (request === listRequest.current) setLoading(false); }
  }, [activeClassId]);

  useEffect(() => {
    load();
    return () => { listRequest.current += 1; };
  }, [load]);

  function writeAddress(nextView, nextTab, assignmentId) {
    const url = new URL(window.location.href);
    for (const key of ['view', 'filter', 'summary']) url.searchParams.delete(key);
    if (nextView === 'review') {
      url.searchParams.set('view', 'review');
      if (nextTab !== 'review') url.searchParams.set('filter', nextTab);
      if (assignmentId) url.searchParams.set('summary', assignmentId);
    }
    window.history.replaceState(null, '', url);
  }
  function setView(next) { writeAddress(next, tab, null); }
  function setTab(next) { writeAddress('review', next, null); }
  function toggleSummary(id) { writeAddress('review', tab, id === summaryId ? null : id); }

  // A legacy filter-only address still identifies Review when the teacher switches classes.
  useEffect(() => {
    if (view === 'review' && !params.get('view')) writeAddress(view, tab, summaryId);
  }, [params, view, tab, summaryId]);

  useEffect(() => {
    if (summaryId && !loading) document.getElementById(`summary-${summaryId}`)?.scrollIntoView({ block: 'nearest' });
  }, [summaryId, loading]);

  async function approveReady(sheet) {
    const ids = sheet.readyIds.slice(0, 200);
    if (!ids.length) return;
    setApproving(sheet.assignment_id); setNotice(null);
    try {
      const r = await apiFetch('/api/v1/submissions/approve', { method: 'POST', body: JSON.stringify({ submission_ids: ids }) });
      const left = r.skipped?.length ? ` ${r.skipped.length} still need${r.skipped.length === 1 ? 's' : ''} you.` : '';
      lulia?.refresh();
      setNotice({ text: `${sheet.title}: ${plural(r.approved.length, 'paper')} approved.${left}` });
      await load();
    } catch (e) { setNotice({ bad: true, text: plainError(e, "Lulia couldn't approve those papers. They are as they were.") }); }
    setApproving(null);
  }

  function summaryActions(data) {
    const { first_id, ready_ids, needs, ready } = data.waiting;
    return <QueueActions firstId={first_id} readyIds={ready_ids} waiting={needs + ready}
      questionHref={questionReviewHref(data.assignment_id, activeClassId, needs + ready)}
      approving={approving === data.assignment_id} onApprove={() => approveReady({ ...data, readyIds: ready_ids })} />;
  }

  const sheets = useMemo(() => sheetsOf(items), [items]);
  const start = useMemo(() => startReviewing(sheets), [sheets]);
  const current = TABS.find((t) => t.id === tab) || TABS[0];
  const shown = sheets
    .map((sheet) => ({ ...sheet, shownRows: sheet.rows.filter(current.shows) }))
    .filter((sheet) => sheet.shownRows.length > 0);
  const counts = {
    review: items.filter(isWaiting).length,
    approved: items.filter((s) => s.review_state === 'approved').length,
  };
  const waiting = counts.review;
  const startHere = view === 'review' && start;
  // The gradebook can point at a sheet older than Review's newest 500 papers.
  const separateSummary = activeClassId && summaryId && !loading && !shown.some((s) => s.assignment_id === summaryId);
  const selectedSheet = sheets.find((s) => s.assignment_id === summaryId);

  return (
    <div className={view === 'gradebook' ? 'max-w-[1400px] mx-auto' : 'max-w-[1100px] mx-auto'}>
      {/* Header */}
      <div className="fn-work-heading flex flex-wrap items-center justify-between gap-3 mb-3">
        <div>
          <h1 className="font-serif text-[26px]" style={{ color: 'var(--text-dark)' }}>Grades</h1>
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
            Lulia drafts every grade. Nothing counts until you approve it.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {classroom && (
            <Link href="/grades/classroom"
              className="flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-semibold"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
              <GoogleIcon product="classroom" /> Grade from Classroom
            </Link>
          )}
          {/* On Review, reviewing is what the page is for; Scan & Grade brings papers in, so it steps back. */}
          <Link href="/grading/scan"
            className={startHere ? 'flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-semibold' : 'action-primary flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-semibold'}
            style={startHere ? { background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' } : undefined}>
            <Camera className="w-4 h-4" /> Scan &amp; Grade
          </Link>
          {startHere && (
            <Link href={start.href}
              className="action-primary flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-extrabold">
              <Play className="w-4 h-4" /> Start reviewing
              <span className="font-semibold" style={{ opacity: 0.85 }}>· {plural(start.papers, 'paper')}</span>
            </Link>
          )}
        </div>
      </div>

      <ClassroomAlerts key={activeClassId} classId={activeClassId} />

      {/* Gradebook | Review */}
      <div className="fn-work-tabs flex gap-1.5 mb-4" role="tablist" style={{ borderBottom: '1px solid var(--border)' }}>
        {[['gradebook', 'Gradebook'], ['review', 'Review']].map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={view === id} onClick={() => setView(id)}
            className="px-3.5 pt-2 pb-2.5 text-[14px] font-extrabold flex items-center gap-2"
            style={{ color: view === id ? 'var(--text-dark)' : 'var(--text-mid)', borderBottom: view === id ? '3px solid var(--coral)' : '3px solid transparent', marginBottom: -1 }}>
            {label}
            {id === 'review' && waiting > 0 && (
              <span className="text-[11px] font-bold px-2 py-0.5 rounded-full text-white" style={{ background: 'var(--coral)' }}>{waiting} waiting</span>
            )}
          </button>
        ))}
      </div>

      {view === 'gradebook' ? (
        <Gradebook classId={activeClassId} className={activeClass?.name} onReview={() => setView('review')} />
      ) : (<>
      {/* Which papers */}
      <div className="flex gap-2 mb-5 flex-wrap">
        {TABS.map(t => {
          const count = counts[t.id];
          const active = tab === t.id;
          return (
            <button key={t.id} type="button" onClick={() => setTab(t.id)} aria-pressed={active}
              className="px-3 py-1.5 rounded-xl text-[13px] font-semibold flex items-center gap-2"
              style={active
                ? { background: 'var(--coral)', color: 'white' }
                : { background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
              {t.label}
              {count > 0 && (
                <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full"
                  style={active
                    ? { background: 'rgba(255,255,255,0.25)', color: 'white' }
                    : { background: 'var(--warm-card)', color: 'var(--coral)' }}>
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {notice && <p role={notice.bad ? 'alert' : 'status'} className="text-[13px] mb-3 font-semibold" style={{ color: notice.bad ? 'var(--red)' : 'var(--green-text)' }}>{notice.text}</p>}

      {separateSummary && (
        <section id={`summary-${summaryId}`} className="mb-4 overflow-hidden rounded-card border border-[var(--border)] bg-[var(--warm-card)]">
          <button type="button" onClick={() => toggleSummary(summaryId)} className="m-3 px-2 text-[13px] font-bold underline">Close summary</button>
          {selectedSheet ? (selectedSheet.hasApprovedItemMarks
            ? <ClassSummary assignmentId={summaryId} classId={activeClassId} standalone renderWaiting={summaryActions} />
            : <p className="px-4 pb-3 text-[13px]">Approve papers to see how the class did.</p>)
            : <OlderSheetSummary key={`${activeClassId}|${summaryId}`} assignmentId={summaryId}
              classId={activeClassId} renderWaiting={summaryActions} />}
        </section>
      )}
      {loading ? (
        <div className="space-y-2">
          {[1,2,3].map(i => (
            <div key={i} className="rounded-card animate-pulse"
              style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', height: 64 }} />
          ))}
        </div>
      ) : loadError ? (
        <div role="alert" className="fn-work-empty rounded-card p-10 text-center"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <AlertTriangle className="w-10 h-10 mx-auto mb-3" style={{ color: 'var(--amber)' }} />
          <h3 className="font-serif text-[18px] mb-1" style={{ color: 'var(--text-dark)' }}>These papers didn&apos;t load</h3>
          <p className="text-[13px] mb-4" style={{ color: 'var(--text-mid)' }}>{loadError}</p>
          <button type="button" onClick={load} className="action-primary px-4 py-2 rounded-xl text-[13px] font-bold">Try again</button>
        </div>
      ) : shown.length === 0 ? (
        <div className="fn-work-empty rounded-card p-12 text-center"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <CheckCircle className="w-12 h-12 mx-auto mb-3" style={{ color: 'var(--sage)', opacity: 0.4 }} />
          <h3 className="font-serif text-[18px] mb-1" style={{ color: 'var(--text-dark)' }}>
            {tab === 'review' ? (classroomAlerts?.length ? 'No drafts to approve' : 'All caught up!') : 'No papers yet'}
          </h3>
          <p className="text-[13px] mb-4" style={{ color: 'var(--text-mid)' }}>
            {tab === 'review'
              ? (classroomAlerts?.length ? 'See the new Classroom work above.' : 'Nothing is waiting for you here.')
              : 'Scan a stack to get started.'}
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            <Link href="/grading/scan"
              className="action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-semibold">
              <Camera className="w-4 h-4" /> Scan &amp; Grade
            </Link>
            <button type="button" onClick={() => setView('gradebook')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-semibold"
              style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
              Open the gradebook
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {shown.map((sheet) => (
            <SheetCard key={sheet.key} sheet={sheet} tab={tab} classId={activeClassId}
              summaryOpen={summaryId === sheet.assignment_id} onToggleSummary={() => toggleSummary(sheet.assignment_id)}
              open={opened[sheet.key] ?? shown.length === 1}
              onToggle={() => setOpened((o) => ({ ...o, [sheet.key]: !(o[sheet.key] ?? shown.length === 1) }))}
              approving={approving === sheet.assignment_id} onApprove={() => approveReady(sheet)} renderWaiting={summaryActions}
              onOpenPaper={(id) => router.push(`/grades/${id}`)} />
          ))}
        </div>
      )}
      </>)}
    </div>
  );
}

/** A gradebook link can open a sheet outside the list. Read its availability before opening its summary. */
function OlderSheetSummary({ classId, assignmentId, renderWaiting }) {
  const [paper, setPaper] = useState(undefined);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ class_id: classId, assignment_id: assignmentId, limit: '1' });
    setError(null);
    apiFetch(`/api/v1/submissions?${query}`, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setPaper(data.submissions[0] || null);
    }).catch((e) => {
      if (!controller.signal.aborted) setError(plainError(e, "Lulia couldn't load this sheet's papers."));
    });
    return () => controller.abort();
  }, [classId, assignmentId, attempt]);

  if (error) return <div className="px-4 pb-3" role="alert"><p>{error}</p>
    <button className="font-bold underline" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div>;
  if (paper === undefined) return <p className="px-4 pb-3" role="status">Loading this sheet…</p>;
  if (!paper) return <p className="px-4 pb-3">There are no papers for this sheet in this class.</p>;
  if (!paper.has_approved_item_marks) return <div className="px-4 pb-3"><h2 className="font-bold">{paper.assignment_title}</h2>
    <p>Approve papers to see how the class did.</p></div>;
  return <ClassSummary assignmentId={assignmentId} classId={classId} standalone renderWaiting={renderWaiting} />;
}

/** One sheet: what waits on it, a button into its queue, and its papers in the order the queue takes them. */
function SheetCard({ sheet, tab, open, onToggle, approving, onApprove, onOpenPaper, classId, summaryOpen, onToggleSummary, renderWaiting }) {
  const methods = sheet.methods.map((m) => METHODS[m] || m).join(' and ');
  const facts = [
    methods,
    dayOf(sheet.latest),
    sheet.needs > 0 && `${sheet.needs} need${sheet.needs === 1 ? 's' : ''} you`,
    sheet.ready > 0 && `${sheet.ready} ready to approve`,
    sheet.approved > 0 && `${sheet.approved} of ${sheet.rows.length} approved`,
    sheet.average != null && `average ${sheet.average}%`,
  ].filter(Boolean);
  const rows = sheet.shownRows;
  const listId = `papers-${sheet.key.replace(/[^a-zA-Z0-9-]/g, '')}`;
  const summaryPanelId = `summary-panel-${sheet.key}`;
  const showSummary = summaryOpen && sheet.hasApprovedItemMarks;
  return (
    <section id={`summary-${sheet.assignment_id}`} className="fn-grade-review rounded-card overflow-hidden" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <div className="flex flex-wrap items-center gap-3 px-4 py-3.5">
        <div className="flex-1 min-w-[240px]">
          <h2 className="text-[15px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{sheet.title}</h2>
          <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{facts.join(' · ')}</p>
        </div>
        {!showSummary && <QueueActions readyIds={sheet.readyIds} firstId={sheet.firstId} waiting={sheet.waiting}
          questionHref={questionReviewHref(sheet.assignment_id, classId, sheet.totalWaiting)}
          approving={approving} onApprove={onApprove} />}
        {sheet.hasApprovedItemMarks ? (
          <button type="button" aria-expanded={summaryOpen} aria-controls={summaryPanelId} onClick={onToggleSummary}
            className="px-3.5 py-2 rounded-xl border border-[var(--border)] text-[13px] font-bold"
            style={{ background: summaryOpen ? 'var(--text-dark)' : 'white', color: summaryOpen ? 'white' : 'var(--text-dark)' }}>
            How the class did
          </button>
        ) : !sheet.approved && <span className="text-[13px] text-[var(--text-mid)]">Approve papers to see how the class did.</span>}
      </div>
      {showSummary && (
        <div id={summaryPanelId}><ClassSummary assignmentId={sheet.assignment_id} classId={classId} renderWaiting={renderWaiting} /></div>
      )}
      <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={listId}
        className="w-full flex items-center gap-1.5 px-4 py-2 text-[12.5px] font-bold text-left"
        style={{ borderTop: '1px solid var(--border)', color: 'var(--text-mid)' }}>
        {open ? <ChevronDown className="w-4 h-4" aria-hidden /> : <ChevronRight className="w-4 h-4" aria-hidden />}
        {open ? 'Hide the papers' : `Show the ${plural(rows.length, 'paper')}`}
      </button>
      {open && (
        <table id={listId} className="w-full" style={{ borderTop: '1px solid var(--border)' }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border)' }}>
              {['Student', tab === 'approved' ? null : 'What is left', tab === 'review' ? null : 'Status', 'Score'].filter(Boolean).map(h => (
                <th key={h} className="text-left px-4 py-2.5 text-[10px] uppercase tracking-wider font-bold"
                  style={{ color: 'var(--text-light)' }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => {
              const why = rowReason(s);
              return (
                <tr key={s.submission_id}
                  className="cursor-pointer transition-colors"
                  style={{ borderBottom: '1px solid var(--border)' }}
                  onClick={() => onOpenPaper(s.submission_id)}
                  onMouseEnter={e => e.currentTarget.style.background = 'var(--cream)'}
                  onMouseLeave={e => e.currentTarget.style.background = 'transparent'}>
                  <td className="px-4 py-2.5 text-[13px] font-semibold" style={{ color: 'var(--text-dark)' }}>
                    <Link href={`/grades/${s.submission_id}`} onClick={e => e.stopPropagation()}>{s.student_name || 'Whose paper?'}</Link>
                  </td>
                  {tab !== 'approved' && (
                    <td className="px-4 py-2.5 text-[12.5px]" style={{ color: why?.blocks ? 'var(--text-dark)' : 'var(--text-mid)' }}>
                      {why ? (
                        <span className="inline-flex items-center gap-1.5">
                          {why.blocks && <AlertTriangle className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--amber)' }} aria-hidden />}
                          {why.text}
                        </span>
                      ) : '—'}
                    </td>
                  )}
                  {tab !== 'review' && (
                    <td className="px-4 py-2.5"><StatusPill state={s.review_state} /></td>
                  )}
                  <td className="px-4 py-2.5 text-[13px] font-bold" style={{ color: lowScore(s.percentage) ? 'var(--coral)' : 'var(--text-dark)' }}>
                    {s.percentage != null ? `${Number(s.percentage)}%` : '—'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

function QueueActions({ readyIds, firstId, waiting, questionHref, approving, onApprove }) {
  return (
    <>
      {readyIds.length > 0 && (
        <button type="button" disabled={approving} onClick={onApprove}
          className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-bold disabled:opacity-60"
          style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--teal)' }}>
          {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
          Approve the {Math.min(readyIds.length, 200)} ready
        </button>
      )}
      {questionHref && <Link href={questionHref} className="rounded-xl border border-[var(--border)] px-3.5 py-2 text-[13px] font-bold">
        Question by question
      </Link>}
      {firstId && (
        <Link href={`/grades/${firstId}`}
          className="action-primary flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-extrabold">
          Review {waiting} <ArrowRight className="w-4 h-4" aria-hidden />
        </Link>
      )}
    </>
  );
}

function StatusPill({ state }) {
  const map = {
    needs_you: { Icon: AlertTriangle, color: '#B45309', bg: 'rgba(245,158,11,0.12)', label: 'Needs you' },
    ready:     { Icon: Clock,         color: 'var(--teal)', bg: 'rgba(78,140,150,0.12)', label: 'Ready to approve' },
    approved:  { Icon: CheckCircle,   color: '#16A34A', bg: 'rgba(22,163,74,0.1)',  label: 'Approved' },
  };
  const cfg = map[state] || map.needs_you;
  const { Icon } = cfg;
  return (
    <span className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full"
      style={{ background: cfg.bg, color: cfg.color }}>
      <Icon className="w-3 h-3" /> {cfg.label}
    </span>
  );
}

export default function GradesPage() {
  return (
    <Suspense fallback={<div className="p-8 text-[13px]" style={{ color: 'var(--text-light)' }}>Loading…</div>}>
      <GradesInner />
    </Suspense>
  );
}
