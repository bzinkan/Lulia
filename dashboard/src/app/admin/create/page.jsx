'use client';
import { useEffect, useState } from 'react';
import { adminFetch } from '@/lib/admin';

const WINDOWS = [7, 30, 90];

function fmtMoney(v) {
  if (v === null || v === undefined) return '—';
  return `$${Number(v).toFixed(v < 1 ? 3 : 2)}`;
}
function fmtPct(v) {
  if (v === null || v === undefined) return '—';
  return `${Math.round(Number(v) * 100)}%`;
}
function fmtMinutes(v) {
  if (v === null || v === undefined) return '—';
  const m = Number(v);
  if (m < 90) return `${Math.round(m)} min`;
  if (m < 60 * 48) return `${(m / 60).toFixed(1)} h`;
  return `${(m / 1440).toFixed(1)} d`;
}
function fmtNum(v, digits = 0) {
  if (v === null || v === undefined) return '—';
  return Number(v).toFixed(digits);
}

/**
 * The Create page's numbers (chat-first plan, Phase 4): what decides the next
 * grade band. Read from assignments, create_threads, llm_usage and
 * assignment_events by GET /admin/create-metrics.
 */
export default function AdminCreateMetrics() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true); setError(null);
    adminFetch(`/api/v1/admin/create-metrics?days=${days}`)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [days]);

  const card = (label, value, hint) => (
    <div key={label} className="bg-white rounded-[14px] p-4" style={{ border: '1px solid #E7E5E4' }}>
      <p className="text-[10px] uppercase tracking-wider text-gray-400 mb-1">{label}</p>
      <p className="text-2xl font-bold text-gray-900">{value}</p>
      {hint && <p className="text-xs text-gray-500 mt-1">{hint}</p>}
    </div>
  );

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <h1 className="text-2xl font-semibold" style={{ fontFamily: "'DM Serif Display', serif", color: '#1C1917' }}>Create metrics</h1>
        <div className="flex rounded-lg overflow-hidden border border-gray-300">
          {WINDOWS.map((w) => (
            <button
              key={w}
              type="button"
              onClick={() => setDays(w)}
              className={`px-3 py-1.5 text-sm font-medium ${days === w ? 'bg-orange-500 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`}
            >
              {w} days
            </button>
          ))}
        </div>
      </div>

      {error && <div className="mb-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>}
      {loading || !data ? (
        <div className="animate-pulse space-y-4">{[1, 2, 3].map((i) => <div key={i} className="h-24 bg-white/50 rounded-[14px]" />)}</div>
      ) : (
        <>
          <p className="text-sm text-gray-500 mb-3">Teachers and sheets</p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            {card('Teachers active', fmtNum(data.teachers_active), `${fmtNum(data.threads)} threads`)}
            {card('Fresh sheets', fmtNum(data.fresh_drafts), `${fmtNum(data.fresh_drafts_create)} from Create`)}
            {card('Shelf copies', fmtNum(data.shelf_uses), 'no model cost')}
            {card('Edits · decks', `${fmtNum(data.refines)} · ${fmtNum(data.decks)}`, 'refines, packets, study guides · slide decks')}
          </div>

          <p className="text-sm text-gray-500 mb-3">The plan's questions</p>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
            {card('Shelf-hit rate', fmtPct(data.shelf_hit_rate), 'shelf copies ÷ (shelf copies + fresh from Create)')}
            {card('Refine turns per sheet', fmtNum(data.refine_turns_per_artifact, 2), 'edits ÷ (fresh + shelf)')}
            {card('Time to first export', fmtMinutes(data.time_to_first_print_minutes_median), 'Median from first Create thread to PDF or PowerPoint, among teachers who exported')}
            {card('7-day return', fmtPct(data.seven_day_return), 'Activity 1–7 days after the first activity in this window')}
            {card('PDF exports', fmtNum(data.prints), `${fmtNum(data.pptx_exports)} PowerPoints · ${fmtNum(data.sends)} filed`)}
          </div>

          <p className="text-sm text-gray-500 mb-3">Cost (from llm_usage)</p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            {card('Per fresh sheet', fmtMoney(data.cost_per_fresh), 'brief + content + rubric + judge')}
            {card('Per edit', fmtMoney(data.cost_per_refine), 'patch + key check')}
            {card('Per deck', fmtMoney(data.cost_per_deck), 'Recorded deck calls')}
            {card('Total in window', fmtMoney(data.cost_total), `${fmtNum(data.llm_calls)} model calls`)}
          </div>

          <p className="text-sm text-gray-500 mb-3">Trust</p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {card('Problems reported', fmtNum(data.reports), 'support tickets from the pane')}
            {card('Keys checked on print', fmtNum(data.key_checks), `${fmtNum(data.key_checks_with_problems)} found something`)}
            {card('Fresh cap', data.fresh_cap > 0 ? `${data.fresh_cap} / day` : 'off', data.billing_enabled ? 'billing on' : 'billing off')}
            {card('Capped today', fmtNum(data.teachers_at_cap_today), 'teachers at the limit')}
          </div>
        </>
      )}
    </div>
  );
}
