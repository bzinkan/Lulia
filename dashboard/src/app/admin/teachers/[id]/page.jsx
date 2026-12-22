'use client';
import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { adminFetch } from '@/lib/admin';
import { Button, Card, Empty, ErrorNote, Loading, Row, StatusPill, money, timeAgo } from '@/components/admin/AdminUI';

// Turned on for one teacher at a time while it is a pilot (LULIA_WRITING_FEEDBACK).
function WritingPilot({ teacherId, onError }) {
  const [on, setOn] = useState(null);

  const load = useCallback(async () => {
    try {
      const flag = await adminFetch('/api/v1/admin/features/writing_feedback');
      setOn((flag.overrides || []).some((o) => o.teacher_id === teacherId && o.enabled));
    } catch { setOn(null); }
  }, [teacherId]);
  useEffect(() => { load(); }, [load]);

  async function change() {
    try {
      await adminFetch('/api/v1/admin/features/writing_feedback/override', { method: 'POST', body: JSON.stringify({ teacher_id: teacherId, enabled: !on }) });
      await load();
    } catch (e) { onError(e.message); }
  }

  if (on === null) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 mt-3 pt-3" style={{ borderTop: '1px solid var(--border)' }}>
      <p className="text-sm" style={{ color: 'var(--text-dark)' }}>
        Feedback on student writing (pilot): <strong>{on ? 'on' : 'off'}</strong>
      </p>
      <Button tone={on ? 'danger' : 'good'} onClick={change}>{on ? 'Turn off' : 'Turn on'}</Button>
    </div>
  );
}

export default function AdminTeacherDetail() {
  const params = useParams();
  const [teacher, setTeacher] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setTeacher(await adminFetch(`/api/v1/admin/teachers/${params.id}`)); }
    catch (e) { setError(e.message); }
  }, [params.id]);

  useEffect(() => { load(); }, [load]);

  async function suspend() {
    const reason = window.prompt("Suspend this teacher? They'll be signed out within a minute and their work is kept.\n\nReason (only you see this):", '');
    if (reason === null) return;
    setBusy(true); setError('');
    try {
      await adminFetch(`/api/v1/admin/teachers/${params.id}/suspend`, { method: 'POST', body: JSON.stringify({ reason: reason || null }) });
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function restore() {
    setBusy(true); setError('');
    try {
      await adminFetch(`/api/v1/admin/teachers/${params.id}/unsuspend`, { method: 'POST' });
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  if (!teacher) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  const suspended = teacher.account_status === 'suspended';
  const stats = teacher.stats || {};

  return (
    <div>
      <Link href="/admin/teachers" className="inline-block text-sm font-bold mb-4" style={{ color: 'var(--coral)' }}>‹ Teachers</Link>
      <ErrorNote>{error}</ErrorNote>

      <div className="grid lg:grid-cols-3 gap-4 mb-4">
        <Card className="lg:col-span-2">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <h1 className="font-serif text-3xl" style={{ color: 'var(--text-dark)' }}>{teacher.name}</h1>
              <p className="text-sm" style={{ color: 'var(--text-mid)' }}>{teacher.email}</p>
              <div className="flex flex-wrap items-center gap-2 mt-2">
                <StatusPill status={teacher.account_status} />
                <span className="text-xs" style={{ color: 'var(--text-light)' }}>
                  {teacher.school_name || 'No school'} · {teacher.state_code || 'No state'} ·{' '}
                  {teacher.signs_in_with_google ? 'Google sign-in' : 'Password sign-in'}
                </span>
              </div>
              {suspended && (
                <p className="text-sm mt-3" style={{ color: '#9C3F29' }}>
                  Suspended {timeAgo(teacher.suspended_at)}{teacher.suspended_reason ? `: ${teacher.suspended_reason}` : ''}
                </p>
              )}
            </div>
            {suspended
              ? <Button tone="good" disabled={busy} onClick={restore}>Restore access</Button>
              : <Button tone="danger" disabled={busy} onClick={suspend}>Suspend</Button>}
          </div>
          <div className="grid sm:grid-cols-2 gap-x-8 mt-4 pt-3" style={{ borderTop: '1px solid var(--border)' }}>
            <Row label="Joined" value={teacher.created_at ? new Date(teacher.created_at).toLocaleDateString() : '—'} />
            <Row label="Last active" value={timeAgo(teacher.last_active_at)} />
            <Row label="Plan" value={teacher.tier || 'free'} />
            <Row label="Finished onboarding" value={teacher.onboarding_complete ? 'Yes' : 'No'} />
          </div>
          <WritingPilot teacherId={teacher.teacher_id} onError={setError} />
        </Card>

        <Card title="Usage">
          <Row label="Sheets" value={stats.sheets ?? 0} />
          <Row label="Lesson plans" value={stats.plans ?? 0} />
          <Row label="Classes" value={teacher.classes?.length ?? 0} />
          <Row label="Students (count only)" value={stats.students ?? 0} />
          <Row label="Papers approved" value={stats.papers_approved ?? 0} />
          <Row label="AI this month" value={money(stats.ai_cost_month)} />
          <Row label="AI all time" value={money(stats.ai_cost_total)} />
        </Card>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Classes">
          {(teacher.classes || []).length === 0 ? <Empty>No classes yet.</Empty> : (
            <ul className="text-sm space-y-1.5">
              {teacher.classes.map((c) => (
                <li key={c.class_id} style={{ color: 'var(--text-dark)' }}>{c.name}</li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="lg:col-span-2" title="Recent sheets">
          {(teacher.recent_assignments || []).length === 0 ? <Empty>No sheets yet.</Empty> : (
            <ul className="divide-y" style={{ borderColor: 'var(--border)' }}>
              {teacher.recent_assignments.map((a) => (
                <li key={a.assignment_id} className="flex items-center justify-between gap-3 py-2 text-sm">
                  <span className="truncate" style={{ color: 'var(--text-dark)' }}>{a.title}</span>
                  <span className="text-xs whitespace-nowrap" style={{ color: 'var(--text-light)' }}>{timeAgo(a.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
