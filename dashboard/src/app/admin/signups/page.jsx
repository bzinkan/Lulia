'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { adminFetch } from '@/lib/admin';
import { Button, Card, Empty, ErrorNote, Loading, PageTitle, StatusPill, timeAgo } from '@/components/admin/AdminUI';

const REQUEST_TABS = [
  { key: 'pending', label: 'Waiting' },
  { key: 'approved', label: 'Approved' },
  { key: 'declined', label: 'Declined' },
];

export default function AdminSignups() {
  const [tab, setTab] = useState('joined');
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(null);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteName, setInviteName] = useState('');

  const load = useCallback(async () => {
    try {
      setData(await adminFetch(`/api/v1/admin/signups?status=${tab === 'joined' ? 'pending' : tab}`));
    } catch (e) { setError(e.message); }
  }, [tab]);

  useEffect(() => { load(); }, [load]);

  async function act(id, action, message) {
    setBusy(id); setError(''); setNotice('');
    try {
      await adminFetch(`/api/v1/admin/signups/${id}/${action}`, { method: 'POST', body: action === 'reopen' ? undefined : '{}' });
      setNotice(message);
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(null); }
  }

  async function invite(e) {
    e.preventDefault();
    setBusy('invite'); setError(''); setNotice('');
    try {
      await adminFetch('/api/v1/admin/signups/invite', {
        method: 'POST',
        body: JSON.stringify({ email: inviteEmail.trim(), name: inviteName.trim() || null }),
      });
      setNotice(`${inviteEmail.trim()} can now sign up. Lulia doesn't send invitation emails yet, so let them know.`);
      setInviteEmail(''); setInviteName('');
      await load();
    } catch (e2) { setError(e2.message); }
    finally { setBusy(null); }
  }

  async function toggleOpen() {
    const next = !data.signups_open;
    const question = next
      ? 'Open sign-up? Anyone with a Google account will be able to join Lulia right away.'
      : 'Require approval? New people will wait for you before they can use Lulia. Existing teachers are not affected.';
    if (!window.confirm(question)) return;
    setBusy('switch'); setError(''); setNotice('');
    try {
      await adminFetch('/api/v1/admin/signups/settings', { method: 'PUT', body: JSON.stringify({ open: next }) });
      setNotice(next ? 'Sign-up is open to everyone.' : 'New sign-ups now need your approval.');
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(null); }
  }

  if (!data) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  const counts = data.counts || {};
  const hasRequests = !data.signups_open || (counts.pending || 0) + (counts.approved || 0) + (counts.declined || 0) > 0;
  const tabs = [
    { key: 'joined', label: 'Teachers who joined' },
    ...(hasRequests ? REQUEST_TABS : []),
  ];

  return (
    <div>
      <PageTitle title="Sign-ups" subtitle="See who has joined Lulia." />
      <ErrorNote>{error}</ErrorNote>
      {notice && (
        <p role="status" className="text-sm rounded-lg px-3 py-2 mb-4"
          style={{ background: '#EAF3EF', color: '#3E6B59', border: '1px solid #C6DED3' }}>{notice}</p>
      )}

      <div className={`grid gap-4 mb-6 ${data.signups_open ? '' : 'lg:grid-cols-2'}`}>
        <Card title="Who can join">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
              {data.signups_open
                ? 'Open: anyone can sign up and start right away.'
                : 'By approval: new people wait here until you let them in.'}
            </p>
            <Button tone="plain" disabled={busy === 'switch'} onClick={toggleOpen}>
              {data.signups_open ? 'Require approval' : 'Open sign-up to everyone'}
            </Button>
          </div>
        </Card>

        {!data.signups_open && (
          <Card title="Invite a teacher">
            <form onSubmit={invite} className="flex flex-wrap gap-2">
              <input aria-label="Teacher's Google email" type="email" required value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)} placeholder="teacher@example.com"
                className="flex-1 min-w-48 rounded-lg px-3 py-1.5 text-sm outline-none bg-white" style={{ border: '1px solid var(--border)' }} />
              <input aria-label="Name (optional)" value={inviteName} maxLength={120}
                onChange={(e) => setInviteName(e.target.value)} placeholder="Name (optional)"
                className="flex-1 min-w-36 rounded-lg px-3 py-1.5 text-sm outline-none bg-white" style={{ border: '1px solid var(--border)' }} />
              <Button tone="primary" type="submit" disabled={busy === 'invite'}>Let them in</Button>
            </form>
          </Card>
        )}
      </div>

      <div role="tablist" aria-label="Sign-ups" className="flex flex-wrap gap-1 mb-3">
        {tabs.map((t) => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => { setTab(t.key); setNotice(''); }}
            className="px-3 py-1.5 rounded-lg text-sm font-bold"
            style={tab === t.key
              ? { background: 'var(--text-dark)', color: '#fff' }
              : { background: 'transparent', color: 'var(--text-mid)' }}>
            {t.label} ({counts[t.key] ?? 0})
          </button>
        ))}
      </div>

      <Card>
        {tab === 'joined' ? (
          (data.joined || []).length === 0 ? <Empty>Nobody has signed up yet.</Empty> : (
            <ul className="divide-y" style={{ borderColor: 'var(--border)' }}>
              {data.joined.map((t) => (
                <li key={t.teacher_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 text-sm font-bold">
                      <Link href={`/admin/teachers/${t.teacher_id}`} className="truncate hover:underline" style={{ color: 'var(--text-dark)' }}>{t.name}</Link>
                      {t.account_status !== 'active' && <StatusPill status={t.account_status} />}
                    </p>
                    <p className="text-xs truncate" style={{ color: 'var(--text-light)' }}>
                      {t.email} · joined {timeAgo(t.created_at)}{t.school_name ? ` · ${t.school_name}` : ''}{t.state_code ? ` · ${t.state_code}` : ''}
                    </p>
                  </div>
                  <p className="text-xs whitespace-nowrap" style={{ color: 'var(--text-mid)' }}>
                    {t.sheets} {Number(t.sheets) === 1 ? 'sheet' : 'sheets'} · active {timeAgo(t.last_active_at).toLowerCase()}
                  </p>
                </li>
              ))}
            </ul>
          )
        ) : data.requests.length === 0 ? (
          <Empty>{tab === 'pending' ? 'Nobody is waiting.' : `No ${tab} sign-ups.`}</Empty>
        ) : (
          <ul className="divide-y" style={{ borderColor: 'var(--border)' }}>
            {data.requests.map((r) => (
              <li key={r.request_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
                    <span className="truncate">{r.name || r.email}</span>
                    <StatusPill status={r.status} />
                    {r.teacher_id && <span className="text-xs font-bold" style={{ color: 'var(--sage)' }}>Joined</span>}
                  </p>
                  <p className="text-xs truncate" style={{ color: 'var(--text-light)' }}>
                    {r.email} · {r.source === 'invite' ? 'Invited' : 'Asked'} {timeAgo(r.requested_at)}
                    {r.attempts > 1 ? ` · tried ${r.attempts} times` : ''}
                    {r.decided_by ? ` · by ${r.decided_by}` : ''}
                  </p>
                </div>
                {!r.teacher_id && (
                  <div className="flex gap-2">
                    {r.status !== 'approved' && (
                      <Button tone="good" disabled={busy === r.request_id}
                        onClick={() => act(r.request_id, 'approve', `${r.email} can now sign up. Lulia doesn't email them yet, so let them know.`)}>
                        Approve
                      </Button>
                    )}
                    {r.status !== 'declined' && (
                      <Button tone="danger" disabled={busy === r.request_id}
                        onClick={() => act(r.request_id, 'decline', `${r.email} was declined.`)}>
                        Decline
                      </Button>
                    )}
                    {r.status !== 'pending' && (
                      <Button disabled={busy === r.request_id}
                        onClick={() => act(r.request_id, 'reopen', `${r.email} is back in the waiting list.`)}>
                        Move to waiting
                      </Button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
