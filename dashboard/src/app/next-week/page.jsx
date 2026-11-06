'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  ArrowRight, BookOpen, CalendarDays, CheckCircle, FileText, Loader2,
  ImagePlus, Languages, ListPlus, RefreshCw, Scissors, ShieldCheck, Sparkles,
  Upload, Wand2,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import QualityScorecard from '@/components/QualityScorecard';

const MATERIALS = [
  { id: 'worksheet', label: 'Worksheet', icon: FileText },
  { id: 'quiz_test', label: 'Exit ticket + quiz', icon: CheckCircle },
  { id: 'interactive', label: 'Interactive', icon: Sparkles },
  { id: 'slides', label: 'Slides', icon: BookOpen },
];

const ARTIFACT_ACTIONS = [
  { id: 'regenerate', label: 'Regenerate', icon: RefreshCw },
  { id: 'make_easier', label: 'Make easier', icon: Wand2 },
  { id: 'make_shorter', label: 'Make shorter', icon: Scissors },
  { id: 'add_visuals', label: 'Add visuals', icon: ImagePlus },
  { id: 'add_word_bank', label: 'Add word bank', icon: ListPlus },
  { id: 'add_ell_support', label: 'Add ELL support', icon: Languages },
];

// All week math is done in LOCAL calendar days. Mixing a local getDay() with
// toISOString() (UTC) shifted week_start by a day for every teacher west of UTC.
function monday(date) {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const day = d.getDay();
  d.setDate(d.getDate() - day + (day === 0 ? -6 : 1));
  return d;
}

function iso(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

// <input type="date"> values are plain YYYY-MM-DD; parse them as local dates,
// never via new Date(string), which treats them as UTC midnight.
function fromInput(value) {
  const [y, m, d] = value.split('-').map(Number);
  return new Date(y, m - 1, d);
}

export default function NextWeekPage() {
  const { activeClassId, activeClass } = useClassContext();
  const [weekStart, setWeekStart] = useState(() => monday(new Date()));
  const [days, setDays] = useState(5);
  const [include, setInclude] = useState(['worksheet', 'quiz_test']);
  const [dna, setDna] = useState(null);
  const [plan, setPlan] = useState(null);
  const [pack, setPack] = useState(null);
  const [busy, setBusy] = useState(false);
  const [approving, setApproving] = useState(false);
  const [artifactBusy, setArtifactBusy] = useState({});
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!activeClassId) return;
    loadDna();
  }, [activeClassId]);

  const dnaSummary = dna?.summary_json;
  const dailyPlans = plan?.daily_plans || plan?.plan_data?.daily_plans || [];
  const generatedAssignments = pack?.assignments || plan?.generation_progress?.assignments || [];

  async function loadDna() {
    try {
      const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna`);
      setDna(data.status === 'missing' ? null : data);
    } catch {
      setDna(null);
    }
  }

  async function analyzeDna() {
    if (!activeClassId) return;
    setBusy(true); setError(null);
    try {
      const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna/analyze`, { method: 'POST' });
      setDna(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function toggleMaterial(id) {
    setInclude(prev => prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]);
  }

  async function preview() {
    if (!activeClassId) return;
    setBusy(true); setError(null); setPlan(null); setPack(null);
    try {
      const data = await apiFetch('/api/v1/next-week/preview', {
        method: 'POST',
        body: JSON.stringify({
          class_id: activeClassId,
          week_start: iso(weekStart),
          days,
          include,
          content_source: 'curriculum',
        }),
      });
      setPlan(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    if (!plan?.plan_id) return;
    setApproving(true); setError(null);
    try {
      await apiFetch(`/api/v1/next-week/${plan.plan_id}/approve`, {
        method: 'PUT',
        body: JSON.stringify({ sync_to_classroom: false }),
      });
      await poll(plan.plan_id);
    } catch (e) {
      setError(e.message);
      setApproving(false);
    }
  }

  async function poll(planId) {
    for (let i = 0; i < 120; i++) {
      await new Promise(r => setTimeout(r, 3000));
      try {
        const data = await apiFetch(`/api/v1/next-week/${planId}`);
        setPack(data);
        if (['complete', 'partial', 'failed'].includes(data.status)) {
          setApproving(false);
          return;
        }
      } catch {
        // transient poll errors are fine
      }
    }
    setApproving(false);
    setError('Generation is still running. Check back in a minute.');
  }

  async function approveArtifact(assignmentId) {
    const key = `${assignmentId}:approve`;
    setArtifactBusy(prev => ({ ...prev, [key]: true }));
    setError(null);
    try {
      await apiFetch(`/api/v1/assignments/${assignmentId}/approval`, {
        method: 'PUT',
        body: JSON.stringify({ status: 'approved' }),
      });
      if (pack?.plan_id) {
        const refreshed = await apiFetch(`/api/v1/next-week/${pack.plan_id}`);
        setPack(refreshed);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setArtifactBusy(prev => ({ ...prev, [key]: false }));
    }
  }

  async function reviseArtifact(assignmentId, action) {
    const key = `${assignmentId}:${action}`;
    setArtifactBusy(prev => ({ ...prev, [key]: true }));
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/assignments/${assignmentId}/revise`, {
        method: 'POST',
        body: JSON.stringify({ action, replace_in_plan: true }),
      });
      const planId = res.plan_id || pack?.plan_id || plan?.plan_id;
      if (planId) {
        await poll(planId);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setArtifactBusy(prev => ({ ...prev, [key]: false }));
    }
  }

  const weekLabel = useMemo(() => weekStart.toLocaleDateString(undefined, {
    month: 'short', day: 'numeric',
  }), [weekStart]);

  if (!activeClassId) {
    return (
      <div className="max-w-[900px] mx-auto text-center py-16">
        <CalendarDays className="w-12 h-12 mx-auto mb-4" style={{ color: 'var(--text-light)' }} />
        <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark)' }}>Select a class</h1>
        <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
          Next Week packs are built from a class curriculum and materials.
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-[1120px] mx-auto space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div>
          <h1 className="font-serif text-[28px]" style={{ color: 'var(--text-dark)' }}>
            Next Week
          </h1>
          <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
            {activeClass?.name} · {weekLabel} · Library-first, quality-checked pack
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/library"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold"
            style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
            <Upload className="w-4 h-4" /> Add materials
          </Link>
          <button onClick={preview} disabled={busy || include.length === 0}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold text-white disabled:opacity-50"
            style={{ background: 'var(--coral)' }}>
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            Build preview
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-card p-4 text-[13px]" style={{ background: '#FEF2F2', color: '#B91C1C', border: '1px solid #EF4444' }}>
          {error}
        </div>
      )}

      <section className="grid grid-cols-1 lg:grid-cols-[1.1fr_0.9fr] gap-4">
        <div className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>
                What Lulia learned
              </h2>
              <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
                This pack uses your curriculum position, uploaded examples, and class context.
              </p>
            </div>
            <button onClick={analyzeDna} disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
              style={{ background: 'var(--cream)', color: 'var(--coral)' }}>
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
          </div>
          {dnaSummary ? (
            <div className="mt-4 space-y-2">
              <p className="text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>
                {dnaSummary.headline}
              </p>
              {(dnaSummary.what_lulia_learned || []).map(line => (
                <div key={line} className="flex items-start gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
                  <CheckCircle className="w-4 h-4 mt-0.5 flex-shrink-0" style={{ color: 'var(--sage)' }} />
                  <span>{line}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-4 rounded-xl p-4" style={{ background: 'var(--cream)' }}>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                Upload a pacing guide and a few old materials, then refresh this summary.
              </p>
            </div>
          )}
        </div>

        <div className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Pack setup</h2>
          <div className="grid grid-cols-2 gap-3 mt-4">
            <label className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
              Week start
              <input type="date" value={iso(weekStart)} onChange={e => e.target.value && setWeekStart(monday(fromInput(e.target.value)))}
                className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
                style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
            </label>
            <label className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
              Teaching days
              <select value={days} onChange={e => setDays(Number(e.target.value))}
                className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
                style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
                {[1,2,3,4,5].map(d => <option key={d} value={d}>{d} day{d > 1 ? 's' : ''}</option>)}
              </select>
            </label>
          </div>
          <div className="grid grid-cols-2 gap-2 mt-4">
            {MATERIALS.map(({ id, label, icon: Icon }) => {
              const active = include.includes(id);
              return (
                <button key={id} onClick={() => toggleMaterial(id)}
                  className="flex items-center gap-2 rounded-xl px-3 py-2 text-[12px] font-bold text-left"
                  style={{
                    background: active ? 'rgba(216,108,82,0.1)' : 'var(--cream)',
                    color: active ? 'var(--coral)' : 'var(--text-mid)',
                    border: active ? '1px solid var(--coral)' : '1px solid var(--border)',
                  }}>
                  <Icon className="w-4 h-4" /> {label}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {dailyPlans.length > 0 && (
        <section className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>
                Preview
              </h2>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                Review the week, then approve to build materials.
              </p>
            </div>
            <button onClick={approve} disabled={approving}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold text-white disabled:opacity-50"
              style={{ background: 'var(--sage)' }}>
              {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4" />}
              Approve & build
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-3">
            {dailyPlans.map(day => (
              <div key={`${day.day}-${day.date}`} className="rounded-xl p-4" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--coral)' }}>
                  {day.day} {day.date ? `· ${day.date}` : ''}
                </div>
                <h3 className="font-serif text-[17px] mt-1" style={{ color: 'var(--text-dark)' }}>
                  {day.title || 'Lesson day'}
                </h3>
                <p className="text-[12px] mt-2 line-clamp-4" style={{ color: 'var(--text-mid)' }}>
                  {(day.procedures || [])[0]?.description || day.objective || 'Standards-aligned lesson sequence'}
                </p>
                <div className="flex flex-wrap gap-1 mt-3">
                  {(day.work_orders || []).map((wo, idx) => (
                    <span key={idx} className="text-[10px] px-2 py-0.5 rounded-full"
                      style={{ background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                      {wo.output_template_id}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {(approving || generatedAssignments.length > 0) && (
        <section className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="w-5 h-5" style={{ color: 'var(--sage)' }} />
            <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>
              Generated pack
            </h2>
          </div>
          {generatedAssignments.length === 0 ? (
            <div className="flex items-center gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
              <Loader2 className="w-4 h-4 animate-spin" /> Building materials...
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {generatedAssignments.map(item => {
                const qualityPassed = item.quality?.status === 'passed';
                const isComplete = item.status === 'complete';
                const anyBusy = Object.entries(artifactBusy).some(([key, value]) => (
                  value && key.startsWith(`${item.assignment_id}:`)
                ));
                return (
                <div key={item.assignment_id || `${item.day}-${item.template}`}
                  className="rounded-xl p-4" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>
                        {item.day} · {item.template} · {item.source || 'generate'}
                      </div>
                      <h3 className="font-serif text-[18px] mt-1" style={{ color: 'var(--text-dark)' }}>
                        {item.title || 'Material'}
                      </h3>
                    </div>
                    <span className="text-[11px] font-bold px-2 py-0.5 rounded-full"
                      style={{ background: item.status === 'complete' ? 'var(--green-bg, #DCFCE7)' : '#FEF3C7', color: item.status === 'complete' ? 'var(--green-text, #16A34A)' : 'var(--amber)' }}>
                      {item.status}
                    </span>
                  </div>
                  <div className="mt-3">
                    <QualityScorecard quality={item.quality} />
                  </div>
                  {item.assignment_id && isComplete && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      <Link href={`/assignments/${item.assignment_id}`}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
                        style={{ background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                        <FileText className="w-3.5 h-3.5" /> Open/Edit
                      </Link>
                      <button onClick={() => approveArtifact(item.assignment_id)}
                        disabled={!qualityPassed || artifactBusy[`${item.assignment_id}:approve`]}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold text-white disabled:opacity-50"
                        style={{ background: qualityPassed ? 'var(--sage)' : 'var(--text-light)' }}>
                        {artifactBusy[`${item.assignment_id}:approve`] ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle className="w-3.5 h-3.5" />}
                        {qualityPassed ? 'Approve' : 'Needs quality'}
                      </button>
                      {ARTIFACT_ACTIONS.map(({ id, label, icon: Icon }) => {
                        const key = `${item.assignment_id}:${id}`;
                        return (
                          <button key={id}
                            onClick={() => reviseArtifact(item.assignment_id, id)}
                            disabled={anyBusy}
                            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50"
                            style={{ background: 'white', color: 'var(--coral)', border: '1px solid var(--border)' }}>
                            {artifactBusy[key] ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Icon className="w-3.5 h-3.5" />}
                            {label}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
                );
              })}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
