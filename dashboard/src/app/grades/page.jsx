'use client';
import { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { CheckCircle, AlertTriangle, Camera, Clock, Inbox, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { loadGoogleProviders } from '@/lib/googleIntegrations';
import { useClassContext } from '@/components/ClassContext';
import Gradebook from '@/components/gradebook/Gradebook';
import { gradesView } from '@/lib/gradebook.mjs';

// A grade is a draft until the teacher approves it. Review is where drafts are checked
// and approved; the Gradebook (Phase 89) shows every student against every sheet. Grades
// opens on the Gradebook; a link that means "approve these" asks for ?view=review.
const METHODS = { scan_batch: 'Scan', classroom_slides: 'Classroom', digital: 'Online', manual: 'Typed in' };
const TABS = [
  { id: 'review', label: 'Needs you', status: 'needs_you' },
  { id: 'ready', label: 'Ready to approve', status: 'ready' },
  { id: 'approved', label: 'Approved', status: 'approved' },
  { id: 'all', label: 'All', status: null },
];

function GradesInner() {
  const params = useSearchParams();
  const router = useRouter();
  const { activeClassId, classes } = useClassContext();
  const activeClass = (classes || []).find(c => c.class_id === activeClassId);
  const initialTab = TABS.some(t => t.id === params.get('filter')) ? params.get('filter') : 'review';
  const [tab, setTab] = useState(initialTab);
  const [view, setViewState] = useState(() => gradesView(params));
  const [submissions, setSubmissions] = useState([]);
  const [counts, setCounts] = useState({ review: 0, ready: 0, approved: 0 });
  const [loading, setLoading] = useState(true);
  const [approving, setApproving] = useState(false);
  const [notice, setNotice] = useState(null);      // { text, bad }
  const [loadError, setLoadError] = useState(null);
  const [classroom, setClassroom] = useState(false);

  useEffect(() => {
    loadGoogleProviders().then((p) => setClassroom(Boolean(p.classroom?.enabled && p.drive?.enabled)));
  }, []);

  useEffect(() => { load(); }, [tab, activeClassId]);

  async function load() {
    setLoading(true); setLoadError(null);
    try {
      const t = TABS.find(x => x.id === tab);
      // Scope to the active environment (class). /grades is class-scoped, so
      // activeClassId is set; guard anyway.
      const clsParam = activeClassId ? `class_id=${activeClassId}` : '';
      const all = await apiFetch(`/api/v1/submissions?limit=500${clsParam ? `&${clsParam}` : ''}`);
      const items = all.submissions || [];
      setSubmissions(t?.status ? items.filter(s => s.review_state === t.status) : items);
      setCounts({
        review: items.filter(s => s.review_state === 'needs_you').length,
        ready: items.filter(s => s.review_state === 'ready').length,
        approved: items.filter(s => s.review_state === 'approved').length,
      });
    } catch (e) {
      // A list that could not be read is not an empty list: never say there is nothing waiting (Phase 141).
      console.error(e);
      setSubmissions([]);
      setLoadError(plainError(e, "Lulia couldn't load this class's papers. Nothing was changed."));
    }
    finally { setLoading(false); }
  }

  function writeView(next) {
    const url = new URL(window.location.href);
    url.searchParams.delete('filter');
    if (next === 'review') url.searchParams.set('view', 'review'); else url.searchParams.delete('view');
    window.history.replaceState(null, '', url);      // null so the router knows this address too
  }
  function setView(next) {
    setViewState(next);
    writeView(next);
  }
  // Opened on Review by one of its lists (?filter=review): say so in the address, so a class tab keeps Review.
  useEffect(() => { if (view === 'review' && params.get('view') !== 'review') writeView('review'); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function approveReady() {
    const ids = submissions.filter(s => s.review_state === 'ready').map(s => s.submission_id).slice(0, 200);
    if (!ids.length) return;
    setApproving(true); setNotice(null);
    try {
      const r = await apiFetch('/api/v1/submissions/approve', { method: 'POST', body: JSON.stringify({ submission_ids: ids }) });
      const left = r.skipped?.length ? ` ${r.skipped.length} still need${r.skipped.length === 1 ? 's' : ''} you.` : '';
      setNotice({ text: `${r.approved.length} ${r.approved.length === 1 ? 'paper' : 'papers'} approved.${left}` });
      await load();
    } catch (e) { setNotice({ bad: true, text: plainError(e, "Lulia couldn't approve those papers. They are as they were.") }); }
    setApproving(false);
  }

  const waiting = counts.review + counts.ready;
  return (
    <div className={view === 'gradebook' ? 'max-w-[1400px] mx-auto' : 'max-w-[1100px] mx-auto'}>
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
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
              <Inbox className="w-4 h-4" /> Grade from Classroom
            </Link>
          )}
          <Link href="/grading/scan"
            className="action-primary flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-semibold">
            <Camera className="w-4 h-4" /> Scan &amp; Grade
          </Link>
        </div>
      </div>

      {/* Gradebook | Review */}
      <div className="flex gap-1.5 mb-4" role="tablist" style={{ borderBottom: '1px solid var(--border)' }}>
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
      {/* Tabs with badges */}
      <div className="flex gap-2 mb-5 flex-wrap">
        {TABS.map(t => {
          const count = counts[t.id];
          const active = tab === t.id;
          return (
            <button key={t.id} onClick={() => setTab(t.id)}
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

      {tab === 'ready' && submissions.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 mb-4 rounded-xl px-4 py-3" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <p className="flex-1 min-w-[220px] text-[13px]" style={{ color: 'var(--text-mid)' }}>
            Lulia found nothing to question on these. Open any of them to check, or approve them together.
          </p>
          <button type="button" disabled={approving} onClick={approveReady}
            className="action-primary flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold">
            {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
            Approve the {submissions.length}
          </button>
        </div>
      )}
      {notice && <p role={notice.bad ? 'alert' : 'status'} className="text-[13px] mb-3 font-semibold" style={{ color: notice.bad ? 'var(--red)' : 'var(--green-text)' }}>{notice.text}</p>}

      {/* Submissions */}
      {loading ? (
        <div className="space-y-2">
          {[1,2,3].map(i => (
            <div key={i} className="rounded-card animate-pulse"
              style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', height: 64 }} />
          ))}
        </div>
      ) : loadError ? (
        <div role="alert" className="rounded-card p-10 text-center"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <AlertTriangle className="w-10 h-10 mx-auto mb-3" style={{ color: 'var(--amber)' }} />
          <h3 className="font-serif text-[18px] mb-1" style={{ color: 'var(--text-dark)' }}>These papers didn&apos;t load</h3>
          <p className="text-[13px] mb-4" style={{ color: 'var(--text-mid)' }}>{loadError}</p>
          <button type="button" onClick={load} className="action-primary px-4 py-2 rounded-xl text-[13px] font-bold">Try again</button>
        </div>
      ) : submissions.length === 0 ? (
        <div className="rounded-card p-12 text-center"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <CheckCircle className="w-12 h-12 mx-auto mb-3" style={{ color: 'var(--sage)', opacity: 0.4 }} />
          <h3 className="font-serif text-[18px] mb-1" style={{ color: 'var(--text-dark)' }}>
            {tab === 'review' || tab === 'ready' ? 'All caught up!' : 'No papers yet'}
          </h3>
          <p className="text-[13px] mb-4" style={{ color: 'var(--text-mid)' }}>
            {tab === 'review' || tab === 'ready'
              ? 'Nothing is waiting for you here.'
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
        <div className="rounded-card overflow-hidden"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <table className="w-full">
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border)' }}>
                {['Student', 'Assignment', 'Method', 'Status', 'Score', 'Date'].map(h => (
                  <th key={h} className="text-left px-4 py-3 text-[10px] uppercase tracking-wider font-bold"
                    style={{ color: 'var(--text-light)' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {submissions.map(s => (
                <tr key={s.submission_id}
                  className="cursor-pointer transition-colors"
                  style={{ borderBottom: '1px solid var(--border)' }}
                  onClick={() => router.push(`/grades/${s.submission_id}`)}
                  onMouseEnter={e => e.currentTarget.style.background = 'var(--cream)'}
                  onMouseLeave={e => e.currentTarget.style.background = 'transparent'}>
                  <td className="px-4 py-3 text-[13px] font-semibold" style={{ color: 'var(--text-dark)' }}>
                    <Link href={`/grades/${s.submission_id}`} onClick={e => e.stopPropagation()}>{s.student_name || 'Unknown'}</Link>
                  </td>
                  <td className="px-4 py-3 text-[12px]" style={{ color: 'var(--text-mid)' }}>
                    {s.assignment_title || '—'}
                  </td>
                  <td className="px-4 py-3 text-[11px] uppercase font-semibold" style={{ color: 'var(--text-light)' }}>
                    {METHODS[s.submission_method] || s.submission_method || s.item_type || '—'}
                  </td>
                  <td className="px-4 py-3">
                    <StatusPill state={s.review_state} />
                  </td>
                  <td className="px-4 py-3 text-[13px] font-bold" style={{ color: 'var(--coral)' }}>
                    {s.percentage != null ? `${s.percentage}%` : '—'}
                  </td>
                  <td className="px-4 py-3 text-[11px]" style={{ color: 'var(--text-light)' }}>
                    {s.created_at ? new Date(s.created_at).toLocaleDateString() : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      </>)}
    </div>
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
