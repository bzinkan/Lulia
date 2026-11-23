'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Shield } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { adminFetch, adminPasswordLogin, getAdminToken, openAdminSession } from '@/lib/admin';
import GoogleButton from '@/components/GoogleButton';
import { Button, Card, ErrorNote, Loading } from '@/components/admin/AdminUI';

const adminNav = [
  { label: 'Today', href: '/admin' },
  { label: 'Sign-ups', href: '/admin/signups', badge: true },
  { label: 'Teachers', href: '/admin/teachers' },
  { label: 'Costs', href: '/admin/costs' },
  { label: 'Errors', href: '/admin/errors' },
  { label: 'Health', href: '/admin/health' },
  { label: 'Audit', href: '/admin/audit' },
];

function AdminDoor({ state, onPasswordSuccess }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  async function submit(e) {
    e.preventDefault();
    setError('');
    if (await adminPasswordLogin(email, password)) onPasswordSuccess();
    else setError('Invalid credentials');
  }

  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <Card className="w-full max-w-sm">
        <h1 className="font-serif text-2xl text-center mb-2" style={{ color: 'var(--text-dark)' }}>Super Admin</h1>
        {state.denied ? (
          <p className="text-sm text-center" style={{ color: 'var(--text-mid)' }}>
            This account doesn&apos;t have admin access.
          </p>
        ) : (
          <p className="text-sm text-center mb-5" style={{ color: 'var(--text-mid)' }}>
            Confirm it&apos;s you to continue.
          </p>
        )}
        {!state.denied && state.google && <GoogleButton />}
        {!state.denied && state.password && (
          <form onSubmit={submit} className="space-y-3 mt-3">
            <ErrorNote>{error}</ErrorNote>
            <input aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} type="email" required placeholder="Email"
              className="w-full rounded-lg px-3 py-2 text-sm outline-none" style={{ border: '1px solid var(--border)' }} />
            <input aria-label="Password" value={password} onChange={(e) => setPassword(e.target.value)} type="password" required placeholder="Password"
              className="w-full rounded-lg px-3 py-2 text-sm outline-none" style={{ border: '1px solid var(--border)' }} />
            <Button tone="primary" className="w-full py-2.5" type="submit">Sign in</Button>
          </form>
        )}
      </Card>
    </div>
  );
}

export default function AdminLayout({ children }) {
  const pathname = usePathname();
  const [door, setDoor] = useState({ checking: true });
  const [waiting, setWaiting] = useState(0);

  useEffect(() => {
    let active = true;
    (async () => {
      if (getAdminToken()) { if (active) setDoor({ open: true }); return; }
      let providers = { google: false, password: true };
      try { providers = await apiFetch('/api/v1/auth/providers'); } catch { /* use the default */ }
      if (providers.google) {
        const result = await openAdminSession();
        if (!active) return;
        if (result === 'ok') { setDoor({ open: true }); return; }
        setDoor({ ...providers, denied: result === 'not_an_admin' });
        return;
      }
      if (active) setDoor(providers);
    })();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!door.open) return;
    adminFetch('/api/v1/admin/signups?status=pending&limit=1')
      .then((d) => setWaiting(d.counts?.pending || 0))
      .catch(() => {});
  }, [door.open, pathname]);

  return (
    <div style={{ background: 'var(--warm-bg)', minHeight: '100vh' }}>
      <header className="sticky top-0 z-50" style={{ background: 'var(--text-dark)' }}>
        <div className="flex items-center justify-between px-6 py-3">
          <div className="flex items-center gap-2.5">
            <Shield className="w-5 h-5" style={{ color: 'var(--mustard)' }} aria-hidden="true" />
            <span className="font-serif text-lg text-white">Lulia Super Admin</span>
          </div>
          <Link href="/dashboard" className="text-xs font-bold text-white/70 hover:text-white">
            Back to Lulia ›
          </Link>
        </div>
        {door.open && (
          <nav aria-label="Admin" className="flex gap-1 px-4 pb-2 overflow-x-auto">
            {adminNav.map((item) => {
              const active = item.href === '/admin' ? pathname === '/admin' : pathname.startsWith(item.href);
              return (
                <Link key={item.href} href={item.href} aria-current={active ? 'page' : undefined}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-bold whitespace-nowrap"
                  style={active ? { background: 'var(--coral)', color: '#fff' } : { color: 'rgba(255,255,255,0.72)' }}>
                  {item.label}
                  {item.badge && waiting > 0 && (
                    <span className="text-[11px] min-w-5 text-center px-1 rounded-full"
                      style={{ background: 'var(--mustard)', color: 'var(--text-dark)' }}>{waiting}</span>
                  )}
                </Link>
              );
            })}
          </nav>
        )}
      </header>
      <main className="p-6 max-w-6xl mx-auto">
        {door.checking && <Loading />}
        {!door.checking && !door.open && (
          <AdminDoor state={door} onPasswordSuccess={() => setDoor({ open: true })} />
        )}
        {door.open && children}
      </main>
    </div>
  );
}
