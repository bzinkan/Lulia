'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Search } from 'lucide-react';
import { adminFetch } from '@/lib/admin';
import { Card, Empty, ErrorNote, Loading, PageTitle, StatusPill, money, timeAgo } from '@/components/admin/AdminUI';

const SORTS = [
  { key: 'recent', label: 'Newest' },
  { key: 'active', label: 'Last active' },
  { key: 'cost', label: 'AI cost' },
  { key: 'name', label: 'Name' },
];

export default function AdminTeachers() {
  const [teachers, setTeachers] = useState(null);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState('recent');
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const q = new URLSearchParams({ sort });
        if (search.trim()) q.set('search', search.trim());
        const data = await adminFetch(`/api/v1/admin/teachers?${q}`);
        if (active) { setTeachers(data.teachers || []); setTotal(data.total || 0); setError(''); }
      } catch (e) { if (active) setError(e.message); }
    }, search ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [search, sort]);

  return (
    <div>
      <PageTitle title="Teachers" subtitle={`${total} ${total === 1 ? 'teacher' : 'teachers'}`}>
        <div className="flex flex-wrap gap-2">
          <label className="relative">
            <span className="sr-only">Search teachers</span>
            <Search className="w-4 h-4 absolute left-3 top-2.5" style={{ color: 'var(--text-light)' }} aria-hidden="true" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name or email"
              className="pl-9 pr-3 py-2 rounded-lg text-sm bg-white outline-none w-60" style={{ border: '1px solid var(--border)' }} />
          </label>
          <label>
            <span className="sr-only">Sort by</span>
            <select value={sort} onChange={(e) => setSort(e.target.value)}
              className="px-3 py-2 rounded-lg text-sm bg-white outline-none" style={{ border: '1px solid var(--border)' }}>
              {SORTS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </select>
          </label>
        </div>
      </PageTitle>
      <ErrorNote>{error}</ErrorNote>

      {teachers === null ? <Loading /> : (
        <Card className="overflow-x-auto !p-0">
          {teachers.length === 0 ? <Empty>No teachers found.</Empty> : (
            <table className="w-full text-sm">
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                  {['Teacher', 'Status', 'Last active', 'Sheets', 'Classes', 'AI this month', 'Joined'].map((h) => (
                    <th key={h} scope="col" className="text-left px-4 py-3 text-xs font-bold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {teachers.map((t) => (
                  <tr key={t.teacher_id} style={{ borderBottom: '1px solid var(--border)' }} className="hover:bg-white/60">
                    <td className="px-4 py-3">
                      <Link href={`/admin/teachers/${t.teacher_id}`} className="font-bold hover:underline" style={{ color: 'var(--text-dark)' }}>{t.name}</Link>
                      <p className="text-xs" style={{ color: 'var(--text-light)' }}>{t.email}</p>
                    </td>
                    <td className="px-4 py-3"><StatusPill status={t.account_status} /></td>
                    <td className="px-4 py-3 whitespace-nowrap" style={{ color: 'var(--text-mid)' }}>{timeAgo(t.last_active_at)}</td>
                    <td className="px-4 py-3 font-bold" style={{ color: 'var(--text-dark)' }}>{t.sheets}</td>
                    <td className="px-4 py-3" style={{ color: 'var(--text-mid)' }}>{t.classes}</td>
                    <td className="px-4 py-3" style={{ color: 'var(--text-mid)' }}>{money(t.ai_cost_month)}</td>
                    <td className="px-4 py-3 whitespace-nowrap text-xs" style={{ color: 'var(--text-light)' }}>
                      {t.created_at ? new Date(t.created_at).toLocaleDateString() : ''}
                    </td>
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
