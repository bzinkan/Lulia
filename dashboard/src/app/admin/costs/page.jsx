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

  return (
    <div>
      <PageTitle title="Costs" subtitle="Model usage is priced per call. The browser pilot also tracks charges matched to provider billing records." />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <Stat label="AI this month" value={money(costs.ai_cost_month)} hint={`${costs.ai_calls_month} calls`} dot="coral" />
        <Stat label="AI per sheet" value={costs.ai_cost_per_sheet === null ? '—' : money(costs.ai_cost_per_sheet)} hint={`${costs.sheets_month} sheets this month`} dot="teal" />
        <Stat label="AWS estimate" value={`$${costs.aws_monthly_estimate}`} hint="per month, before credits" dot="mustard" />
        <Stat label="Estimated total" value={money(Number(costs.ai_cost_month) + costs.aws_monthly_estimate)} hint="this month, before credits" dot="sage" />
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Top teachers by AI cost">
          {costs.top_teachers.length === 0 ? <Empty>No AI use this month.</Empty> : (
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
              <Row key={m.model} label={`${m.model} (${m.calls})`} value={money(m.cost)} />
            ))
          )}
        </Card>
      </div>
      <BrowserPilotCosts />
    </div>
  );
}
