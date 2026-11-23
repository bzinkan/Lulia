'use client';
import { useEffect, useState } from 'react';
import { adminFetch } from '@/lib/admin';
import { Card, Empty, ErrorNote, Loading, PageTitle, timeAgo } from '@/components/admin/AdminUI';

const RANGES = [
  { hours: 24, label: 'Last 24 hours' },
  { hours: 168, label: 'Last 7 days' },
  { hours: 720, label: 'Last 30 days' },
];

export default function AdminErrors() {
  const [hours, setHours] = useState(168);
  const [groups, setGroups] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setGroups(null);
    adminFetch(`/api/v1/admin/errors/groups?hours=${hours}`)
      .then((d) => { if (active) setGroups(d.groups || []); })
      .catch((e) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [hours]);

  return (
    <div>
      <PageTitle title="Errors" subtitle="The same problem is shown once, with how often it happened.">
        <label>
          <span className="sr-only">Time range</span>
          <select value={hours} onChange={(e) => setHours(Number(e.target.value))}
            className="px-3 py-2 rounded-lg text-sm bg-white outline-none" style={{ border: '1px solid var(--border)' }}>
            {RANGES.map((r) => <option key={r.hours} value={r.hours}>{r.label}</option>)}
          </select>
        </label>
      </PageTitle>
      <ErrorNote>{error}</ErrorNote>

      {groups === null && !error ? <Loading /> : (
        <Card className="overflow-x-auto !p-0">
          {(groups || []).length === 0 ? <Empty>No errors in this period.</Empty> : (
            <table className="w-full text-sm">
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                  {['Times', 'Problem', 'First seen', 'Last seen'].map((h) => (
                    <th key={h} scope="col" className="text-left px-4 py-3 text-xs font-bold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={`${g.error_type}:${g.fingerprint}`} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td className="px-4 py-3 font-extrabold" style={{ color: 'var(--coral-dark)' }}>{g.occurrences}</td>
                    <td className="px-4 py-3 max-w-xl">
                      <p className="font-bold" style={{ color: 'var(--text-dark)' }}>{g.error_type}</p>
                      <p className="text-xs break-words" style={{ color: 'var(--text-mid)' }}>{g.latest_message}</p>
                    </td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap" style={{ color: 'var(--text-light)' }}>{timeAgo(g.first_seen)}</td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap" style={{ color: 'var(--text-light)' }}>{timeAgo(g.last_seen)}</td>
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
