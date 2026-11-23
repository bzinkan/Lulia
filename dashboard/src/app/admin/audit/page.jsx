'use client';
import { useEffect, useState } from 'react';
import { adminFetch } from '@/lib/admin';
import { Card, Empty, ErrorNote, Loading, PageTitle, timeAgo } from '@/components/admin/AdminUI';

const ACTIONS = {
  admin_login: 'Signed in to admin',
  signup_approved: 'Approved a sign-up',
  signup_declined: 'Declined a sign-up',
  signup_reopened: 'Moved a sign-up to waiting',
  signup_invited: 'Invited a teacher',
  signups_opened: 'Opened sign-ups to everyone',
  signups_closed: 'Returned sign-ups to approval',
  suspend_teacher: 'Suspended a teacher',
  unsuspend_teacher: 'Restored a teacher',
};

function detail(log) {
  const m = log.metadata || {};
  if (m.email) return m.email;
  if (m.method) return `with ${m.method}`;
  if (m.reason) return m.reason;
  if (log.target_type === 'teacher' && log.target_id) return `Teacher ${log.target_id.slice(0, 8)}`;
  return '';
}

export default function AdminAudit() {
  const [logs, setLogs] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    adminFetch('/api/v1/admin/audit?limit=200')
      .then((d) => setLogs(d.audit_log || []))
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div>
      <PageTitle title="Audit log" subtitle="Every admin action, newest first." />
      <ErrorNote>{error}</ErrorNote>
      {logs === null && !error ? <Loading /> : (
        <Card className="overflow-x-auto !p-0">
          {(logs || []).length === 0 ? <Empty>No admin actions yet.</Empty> : (
            <table className="w-full text-sm">
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                  {['When', 'Who', 'What', 'Detail'].map((h) => (
                    <th key={h} scope="col" className="text-left px-4 py-3 text-xs font-bold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {logs.map((l) => (
                  <tr key={l.log_id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td className="px-4 py-3 text-xs whitespace-nowrap" style={{ color: 'var(--text-light)' }}
                      title={l.created_at ? new Date(l.created_at).toLocaleString() : ''}>{timeAgo(l.created_at)}</td>
                    <td className="px-4 py-3" style={{ color: 'var(--text-mid)' }}>{l.admin_email}</td>
                    <td className="px-4 py-3 font-bold" style={{ color: 'var(--text-dark)' }}>{ACTIONS[l.action] || l.action}</td>
                    <td className="px-4 py-3 text-xs" style={{ color: 'var(--text-mid)' }}>{detail(l)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}
    </div>
  );
}
