'use client';

import { AlertTriangle, CheckCircle, ShieldCheck } from 'lucide-react';

export default function QualityScorecard({ quality, compact = false }) {
  if (!quality || quality.status === 'missing') {
    return (
      <div className="rounded-xl px-3 py-2 text-[12px]"
        style={{ background: 'var(--cream)', color: 'var(--text-light)', border: '1px solid var(--border)' }}>
        Quality check pending
      </div>
    );
  }

  const passed = quality.status === 'passed';
  const failed = quality.status === 'failed';
  const Icon = passed ? CheckCircle : failed ? AlertTriangle : ShieldCheck;
  const color = passed ? 'var(--sage)' : failed ? '#EF4444' : 'var(--mustard)';
  const bg = passed ? 'rgba(107,160,138,0.12)' : failed ? '#FEF2F2' : '#FEF3C7';
  const issues = quality.issues_json || quality.issues || [];

  return (
    <div className="rounded-xl p-3"
      style={{ background: bg, border: `1px solid ${color}` }}>
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Icon className="w-4 h-4" style={{ color }} />
          <span className="text-[12px] font-bold" style={{ color }}>
            Quality {quality.status?.replace('_', ' ') || 'checked'}
          </span>
        </div>
        <span className="text-[18px] font-serif" style={{ color }}>
          {quality.overall_score ?? '-'}
        </span>
      </div>
      {!compact && issues.length > 0 && (
        <div className="mt-2 space-y-1">
          {issues.slice(0, 3).map((issue, idx) => (
            <p key={`${issue.code || idx}`} className="text-[11px] leading-snug" style={{ color: 'var(--text-mid)' }}>
              {issue.message || issue}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
