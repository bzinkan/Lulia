'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Shield } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { adminFetch, openAdminSession } from '@/lib/admin';
import { FEEDBACK_CHANGED } from '@/lib/productFeedback.mjs';
import GoogleButton from '@/components/GoogleButton';
import { Card, Loading } from '@/components/admin/AdminUI';

const adminNav = [
  { label: 'Today', href: '/admin' },
  { label: 'Sign-ups', href: '/admin/signups', badge: 'signups' },
  { label: 'Teachers', href: '/admin/teachers' },
  { label: 'Costs', href: '/admin/costs' },
  { label: 'Errors', href: '/admin/errors' },
  { label: 'Feedback', href: '/admin/feedback', badge: 'feedback' },
  { label: 'Reports', href: '/admin/support' },
  { label: 'Health', href: '/admin/health' },
  { label: 'Audit', href: '/admin/audit' },
];

function AdminDoor({ state }) {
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
      </Card>
    </div>
  );
}

export default function AdminLayout({ children }) {
  const pathname = usePathname();
  const { logout } = useAuth();
  const [door, setDoor] = useState({ checking: true });
  const [waiting, setWaiting] = useState({ signups: 0, feedback: 0 });     // what each badge counts

  useEffect(() => {
    let active = true;
    (async () => {
      let providers = { google: false };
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
      .then((d) => setWaiting((w) => ({ ...w, signups: d.counts?.pending || 0 })))
      .catch(() => {});
    // The Feedback page says when a message was answered or closed, so its count follows without a reload.
    const countFeedback = () => adminFetch('/api/v1/admin/product-feedback/waiting')
      .then((d) => setWaiting((w) => ({ ...w, feedback: d.waiting || 0 })))
      .catch(() => {});
    countFeedback();
    window.addEventListener(FEEDBACK_CHANGED, countFeedback);
    return () => window.removeEventListener(FEEDBACK_CHANGED, countFeedback);
  }, [door.open, pathname]);

  return (
    <div style={{ background: 'var(--warm-bg)', minHeight: '100vh' }}>
      <header className="sticky top-0 z-50" style={{ background: 'var(--text-dark)' }}>
        <div className="flex items-center justify-between px-6 py-3">
          <div className="flex items-center gap-2.5">
            <Shield className="w-5 h-5" style={{ color: 'var(--mustard)' }} aria-hidden="true" />
            <span className="font-serif text-lg text-white">Lulia Super Admin</span>
          </div>
          <div className="flex items-center gap-4 text-xs font-bold text-white/80">
            <Link href="/dashboard" className="hover:text-white">Back to Lulia ›</Link>
            <button type="button" onClick={() => void logout()} className="hover:text-white">Log out</button>
          </div>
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
                  {item.badge && waiting[item.badge] > 0 && (
                    <span className="text-[11px] min-w-5 text-center px-1 rounded-full"
                      style={{ background: 'var(--mustard)', color: 'var(--text-dark)' }}>{waiting[item.badge]}</span>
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
          <AdminDoor state={door} />
        )}
        {door.open && children}
      </main>
    </div>
  );
}
