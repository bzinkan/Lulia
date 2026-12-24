'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { adminFetch } from '@/lib/admin';
import { Button, Card, Empty, ErrorNote, Loading, PageTitle, Row, Stat, money, timeAgo } from '@/components/admin/AdminUI';

export default function AdminToday() {
  const [data, setData] = useState(null);
  const [waiting, setWaiting] = useState([]);
  const [joined, setJoined] = useState([]);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    try {
      const [today, signups] = await Promise.all([
        adminFetch('/api/v1/admin/today'),
        adminFetch('/api/v1/admin/signups?status=pending&limit=5'),
      ]);
      setData(today);
      setWaiting(signups.requests || []);
      setJoined((signups.joined || []).slice(0, 5));
    } catch (e) { setError(e.message); }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function decide(id, action) {
    setBusyId(id); setError('');
    try {
      await adminFetch(`/api/v1/admin/signups/${id}/${action}`, { method: 'POST', body: '{}' });
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusyId(null); }
  }

  if (!data) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  const { teachers, sheets, papers, errors } = data;
  const today = new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' });

  return (
    <div>
      <PageTitle title="Today" subtitle={today}>
        <span className="text-xs font-bold px-2.5 py-1 rounded-full"
          style={data.signups_open
            ? { background: '#E3F0EA', color: '#3E6B59' }
            : { background: '#FBF3DD', color: '#7A5B12' }}>
          Sign-up {data.signups_open ? 'open' : 'by approval'}
        </span>
      </PageTitle>
      <ErrorNote>{error}</ErrorNote>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {data.signups_waiting > 0 || !data.signups_open
          ? <Stat label="Waiting for you" value={data.signups_waiting} hint="sign-ups to review" dot="mustard" />
          : <Stat label="New this week" value={teachers.new_7d} hint={`${teachers.total} teachers in all`} dot="mustard" />}
        <Stat label="Active this week" value={teachers.active_7d} hint={`of ${teachers.total} teachers`} dot="sage" />
        <Stat label="Made a sheet" value={teachers.made_a_sheet} hint={`of ${teachers.total} teachers`} dot="teal" />
        <Stat label="AI spend this month" value={money(data.ai_spend_month)} hint={`${money(data.ai_spend_24h)} in the last 24 hours`} dot="coral" />
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2" title={waiting.length > 0 ? 'Waiting to join' : 'Newest teachers'}
          action={<Link href="/admin/signups" className="text-sm font-bold" style={{ color: 'var(--coral)' }}>See all ›</Link>}>
          {waiting.length === 0 ? (
            joined.length === 0 ? <Empty>Nobody has signed up yet.</Empty> : (
              <ul className="divide-y" style={{ borderColor: 'var(--border)' }}>
                {joined.map((t) => (
                  <li key={t.teacher_id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <Link href={`/admin/teachers/${t.teacher_id}`} className="block text-sm font-bold truncate hover:underline"
                        style={{ color: 'var(--text-dark)' }}>{t.name}</Link>
                      <p className="text-xs truncate" style={{ color: 'var(--text-light)' }}>{t.email} · joined {timeAgo(t.created_at)}</p>
                    </div>
                    <span className="text-xs font-bold whitespace-nowrap" style={{ color: 'var(--text-mid)' }}>
                      {t.sheets} {Number(t.sheets) === 1 ? 'sheet' : 'sheets'}
                    </span>
                  </li>
                ))}
              </ul>
            )
          ) : (
            <ul className="divide-y" style={{ borderColor: 'var(--border)' }}>
              {waiting.map((r) => (
                <li key={r.request_id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="text-sm font-bold truncate" style={{ color: 'var(--text-dark)' }}>{r.name || r.email}</p>
                    <p className="text-xs truncate" style={{ color: 'var(--text-light)' }}>{r.email} · {timeAgo(r.requested_at)}</p>
                  </div>
                  <div className="flex gap-2">
                    <Button tone="good" disabled={busyId === r.request_id} onClick={() => decide(r.request_id, 'approve')}>Approve</Button>
                    <Button tone="danger" disabled={busyId === r.request_id} onClick={() => decide(r.request_id, 'decline')}>Decline</Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Needs a look">
          <Row label="Errors, last 24 hours" value={errors.errors_24h} />
          <Row label="Different kinds" value={errors.kinds_24h} />
          <Row label="Papers awaiting review" value={papers.waiting_review} />
          <Row label="Suspended teachers" value={teachers.suspended} />
          <Row label="Feedback to read" value={data.feedback_waiting ?? 0} />
          {data.feedback_waiting > 0 && (
            <Link href="/admin/feedback" className="block mt-2 text-sm font-bold" style={{ color: 'var(--coral)' }}>Read feedback ›</Link>
          )}
          {errors.errors_24h > 0 && (
            <Link href="/admin/errors" className="block mt-2 text-sm font-bold" style={{ color: 'var(--coral)' }}>Open errors ›</Link>
          )}
        </Card>

        <Card title="Teachers">
          <Row label="Total" value={teachers.total} />
          <Row label="New this week" value={teachers.new_7d} />
          <Row label="Active, last 24 hours" value={teachers.active_24h} />
        </Card>

        <Card title="Classroom work">
          <Row label="Sheets, last 24 hours" value={sheets.sheets_24h} />
          <Row label="Sheets this week" value={sheets.sheets_7d} />
          <Row label="Papers approved this week" value={papers.approved_7d} />
        </Card>

        <Card title="Money">
          <Row label="AI, last 24 hours" value={money(data.ai_spend_24h)} />
          <Row label="AI this month" value={money(data.ai_spend_month)} />
          <Link href="/admin/costs" className="block mt-2 text-sm font-bold" style={{ color: 'var(--coral)' }}>See costs ›</Link>
        </Card>
      </div>
    </div>
  );
}
