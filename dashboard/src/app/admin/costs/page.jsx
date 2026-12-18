'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { adminFetch } from '@/lib/admin';
import BrowserPilotCosts from '@/components/admin/BrowserPilotCosts';
import { Card, Empty, ErrorNote, Loading, PageTitle, Row, Stat, money } from '@/components/admin/AdminUI';

export default function AdminCosts() {
  const [costs, setCosts] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    adminFetch('/api/v1/admin/costs').then(setCosts).catch((e) => setError(e.message));
  }, []);

  if (!costs) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  const allowance = costs.openai;
  const totals = (key) => costs.by_model.reduce((n, row) => n + Number(row[key] || 0), 0);
  const precise = (n) => n == null ? '—' : Number(n).toLocaleString('en-US', {
    style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 6,
  });

  return (
    <div>
      <PageTitle title="Costs" subtitle="Calendar month estimates use recorded Lulia calls and any matching provider charges." />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <Stat label="Known AI spend" value={money(costs.ai_cost_month)} hint={`${costs.ai_calls_month} calls`} dot="coral" />
        <Stat label="AI per sheet" value={costs.ai_cost_per_sheet === null ? '—' : money(costs.ai_cost_per_sheet)} hint={`${costs.sheets_month} sheets this month`} dot="teal" />
        <Stat label="AWS estimate" value={`$${costs.aws_monthly_estimate}`} hint="per month, before credits" dot="mustard" />
        <Stat label="Estimated total" value={money(Number(costs.ai_cost_month) + costs.aws_monthly_estimate)} hint="this month, before credits" dot="sage" />
      </div>

      {costs.unmeasured > 0 && (
        <p role="status" className="mb-4 text-sm">
          {costs.unmeasured === 1
            ? 'Totals exclude one call with missing price or usage data.'
            : `Totals exclude ${costs.unmeasured} calls with missing price or usage data.`}
        </p>
      )}
      {allowance && (
        <div className="grid lg:grid-cols-2 gap-4 mb-4">
          <Card title="OpenAI allowance">
            <Row label="Monthly allowance" value={precise(allowance.allowance_usd)} />
            <Row label="Known Lulia spend" value={precise(allowance.known_usd)} />
            <Row label="Estimated remaining" value={precise(allowance.estimated_remaining_usd)} />
            <Row label="Cost per exported or sent resource" value={precise(allowance.cost_per_used)} />
            <p className="text-sm mt-3" style={{ color: 'var(--text-mid)' }}>
              The estimate excludes activity outside Lulia. Check the provider for the actual balance and reset date.
              {allowance.unmeasured > 0 && ' Missing usage prevents a remaining estimate.'}
            </p>
            <p className="text-sm mt-2" style={{ color: 'var(--text-mid)' }}>
              This month’s assignment-linked OpenAI spend includes unused drafts. It is divided by {allowance.used_resources} distinct
              completed {allowance.used_resources === 1 ? 'resource' : 'resources'} with a recorded export or send. Repeated exports count once.
            </p>
          </Card>
          <Card title="What the calls covered">
            <Row label={<>Images generated ({totals('generations')} attempts)</>} value={precise(totals('generation_cost'))} />
            <Row label={<>Image edits ({totals('edits')} attempts)</>} value={precise(totals('edit_cost'))} />
            <Row label="Verification" value={precise(totals('verification_cost'))} />
            <Row label={<>Rejected results ({totals('rejected')})</>} value={precise(totals('rejected_cost'))} />
            <Row label="Retries / failed calls" value={<>{totals('retries')} / {totals('failed')}</>} />
            <Row label="Reasoning tokens" value={totals('reasoning').toLocaleString()} />
            <Row label="Cache tokens read / written" value={<>{totals('reads').toLocaleString()} / {totals('writes').toLocaleString()}</>} />
            <p className="text-sm mt-3" style={{ color: 'var(--text-mid)' }}>
              These categories overlap. Rejected results and retries can still incur charges.
            </p>
          </Card>
        </div>
      )}

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Top teachers by AI cost">
          {costs.top_teachers.length === 0 ? <Empty>{costs.ai_calls_month ? 'No costs assigned to teachers yet.' : 'No AI use this month.'}</Empty> : (
            costs.top_teachers.map((t) => (
              <Row key={t.teacher_id}
                label={<Link href={`/admin/teachers/${t.teacher_id}`} className="hover:underline">{t.name}</Link>}
                value={money(t.cost)} />
            ))
          )}
        </Card>
        <Card title="By AI model">
          {costs.by_model.length === 0 ? <Empty>No AI use this month.</Empty> : (
            costs.by_model.map((m) => (
              <Row key={m.model} label={<>{m.model} ({m.calls}){m.unmeasured > 0 && <> · {m.unmeasured} unpriced</>}</>}
                value={m.calls === m.unmeasured ? '—' : precise(m.cost)} />
            ))
          )}
        </Card>
      </div>
      <BrowserPilotCosts />
    </div>
  );
}
