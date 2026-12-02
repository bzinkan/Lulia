'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import {
  ArrowRight, ClipboardCheck, FileText, Lightbulb, Loader2, RefreshCw, Users,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { plainError } from '@/lib/plainError.mjs';

function pct(value) {
  if (value == null || Number.isNaN(Number(value))) return '--';
  return `${Math.round(Number(value))}%`;
}

// Backend artifacts carry title + moves / question_count / duration_minutes
// (no `description`); pick the most useful one-liner for the card.
function artifactDetail(artifact) {
  if (artifact.moves?.length) return `: ${artifact.moves[0]}`;
  if (artifact.question_count) return `: ${artifact.question_count} questions`;
  if (artifact.duration_minutes) return `: ${artifact.duration_minutes} min`;
  return '';
}

function uniqAssignments(submissions) {
  const map = new Map();
  submissions.forEach((s) => {
    if (!s.assignment_id) return;
    const current = map.get(s.assignment_id) || {
      assignment_id: s.assignment_id,
      title: s.assignment_title || 'Untitled assignment',
      submissions: 0,
      total: 0,
      low: 0,
      latest: s.created_at,
    };
    const score = Number(s.percentage);
    current.submissions += 1;
    if (!Number.isNaN(score)) {
      current.total += score;
      if (score < 70) current.low += 1;
    }
    if (s.created_at && (!current.latest || new Date(s.created_at) > new Date(current.latest))) {
      current.latest = s.created_at;
    }
    map.set(s.assignment_id, current);
  });
  return Array.from(map.values()).map((a) => ({
    ...a,
    average: a.submissions ? a.total / a.submissions : null,
  }));
}

export default function ReteachPage() {
  const { activeClassId, activeClass } = useClassContext();
  const [submissions, setSubmissions] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [analyzingId, setAnalyzingId] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (activeClassId) load();
  }, [activeClassId]);

  const assignments = useMemo(() => uniqAssignments(submissions), [submissions]);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [subs, recs] = await Promise.all([
        apiFetch(`/api/v1/submissions?status=approved&limit=200&class_id=${activeClassId}`),
        apiFetch(`/api/v1/evidence-loop/classes/${activeClassId}/recommendations`),
      ]);
      setSubmissions(subs.submissions || []);
      setRecommendations(recs.recommendations || []);
    } catch (e) {
      setError(plainError(e));
    } finally {
      setLoading(false);
    }
  }

  async function analyze(assignmentId) {
    setAnalyzingId(assignmentId);
    setError(null);
    try {
      await apiFetch(`/api/v1/evidence-loop/assignments/${assignmentId}/analyze?class_id=${encodeURIComponent(activeClassId)}`, { method: 'POST' });
      await load();
    } catch (e) {
      setError(plainError(e));
    } finally {
      setAnalyzingId(null);
    }
  }

  if (!activeClassId) {
    return (
      <div className="max-w-[900px] mx-auto text-center py-16">
        <Image src="/icons/reteach.svg" alt="" width={48} height={48} className="mx-auto mb-4" />
        <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark)' }}>Select a class</h1>
        <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
          Reteach recommendations are built from one class at a time.
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-[1120px] mx-auto space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div>
          <h1 className="font-serif text-[28px]" style={{ color: 'var(--text-dark)' }}>
            Reteach
          </h1>
          <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
            {activeClass ? `${activeClass.name} · Grade ${activeClass.grade_level} · ${activeClass.subject}` : 'Current class'}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold"
            style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <Link
            href="/grades"
            className="action-primary inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold"
          >
            Review work <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-card p-4 text-[13px]" style={{ background: '#FEF2F2', color: '#B91C1C', border: '1px solid #EF4444' }}>
          {error}
        </div>
      )}

      <section className="grid grid-cols-1 lg:grid-cols-[0.9fr_1.1fr] gap-4">
        <div className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex items-start justify-between gap-3 mb-4">
            <div>
              <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>
                Evidence
              </h2>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                Pick a graded assignment to diagnose misconceptions.
              </p>
            </div>
            <ClipboardCheck className="w-5 h-5" style={{ color: 'var(--sage)' }} />
          </div>

          {loading ? (
            <div className="space-y-2">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-20 rounded-xl animate-pulse" style={{ background: 'var(--cream)' }} />
              ))}
            </div>
          ) : assignments.length === 0 ? (
            <div className="rounded-xl p-4" style={{ background: 'var(--cream)' }}>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                No graded submissions yet. Grade an exit ticket or worksheet, then come back here.
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {assignments.map((assignment) => (
                <div key={assignment.assignment_id} className="rounded-xl p-4" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="font-serif text-[17px]" style={{ color: 'var(--text-dark)' }}>
                        {assignment.title}
                      </h3>
                      <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>
                        {assignment.submissions} graded · Avg {pct(assignment.average)} · {assignment.low} need support
                      </p>
                    </div>
                    <button
                      onClick={() => analyze(assignment.assignment_id)}
                      disabled={Boolean(analyzingId)}
                      className="action-primary inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
                    >
                      {analyzingId === assignment.assignment_id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Lightbulb className="w-3.5 h-3.5" />}
                      Analyze
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex items-start justify-between gap-3 mb-4">
            <div>
              <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>
                Recommendations
              </h2>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                Suggested groups, reteach moves, and practice materials.
              </p>
            </div>
            <Users className="w-5 h-5" style={{ color: 'var(--teal)' }} />
          </div>

          {loading ? (
            <div className="h-40 rounded-xl animate-pulse" style={{ background: 'var(--cream)' }} />
          ) : recommendations.length === 0 ? (
            <div className="rounded-xl p-5" style={{ background: 'var(--cream)' }}>
              <h3 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>
                No reteach recommendation yet
              </h3>
              <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
                Analyze a graded assignment to create the first class need summary.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {recommendations.map((rec) => {
                const payload = rec.recommendation_json || {};
                const groups = payload.suggested_groups || [];
                const artifacts = payload.generated_practice || [];
                return (
                  <article key={rec.recommendation_id} className="rounded-xl p-4" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                    <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-3">
                      <div>
                        <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--coral)' }}>
                          {rec.status || 'draft'} · {rec.created_at ? new Date(rec.created_at).toLocaleDateString() : ''}
                        </div>
                        <h3 className="font-serif text-[19px] mt-1" style={{ color: 'var(--text-dark)' }}>
                          {payload.summary || 'Targeted reteach plan'}
                        </h3>
                        <p className="text-[13px] mt-2" style={{ color: 'var(--text-mid)' }}>
                          {payload.reteach_plan?.mini_lesson || 'Use evidence from recent work to reteach the highest-need concept.'}
                        </p>
                      </div>
                      <div className="text-[12px] font-bold px-3 py-1 rounded-full self-start" style={{ background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                        {payload.class_need?.students_needing_support || 0} students
                      </div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-4">
                      <div className="rounded-xl p-3" style={{ background: 'white' }}>
                        <div className="flex items-center gap-2 text-[12px] font-bold" style={{ color: 'var(--text-dark)' }}>
                          <Users className="w-4 h-4" style={{ color: 'var(--sage)' }} /> Groups
                        </div>
                        <div className="mt-2 space-y-2">
                          {groups.length === 0 ? (
                            <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>No group split needed yet.</p>
                          ) : groups.map((group) => (
                            <div key={group.label} className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
                              <strong style={{ color: 'var(--text-dark)' }}>{(group.label || '').replace(/_/g, ' ')}</strong>: {group.count} student{group.count === 1 ? '' : 's'}{group.recommended_action ? ` · ${group.recommended_action}` : ''}
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className="rounded-xl p-3" style={{ background: 'white' }}>
                        <div className="flex items-center gap-2 text-[12px] font-bold" style={{ color: 'var(--text-dark)' }}>
                          <FileText className="w-4 h-4" style={{ color: 'var(--coral)' }} /> Practice
                        </div>
                        <div className="mt-2 space-y-2">
                          {artifacts.map((artifact) => (
                            <div key={artifact.type} className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
                              <strong style={{ color: 'var(--text-dark)' }}>{artifact.title}</strong>{artifactDetail(artifact)}
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
