'use client';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { useAuth } from './AuthContext';
import Sidebar from './Sidebar';
import ChatSidebar from './ChatSidebar';
import AppShell from './AppShell';
import MainContentShell from './MainContentShell';

/**
 * Decides BOTH what chrome renders and whether the user is allowed on a route.
 *
 *   /, /login         → public, bare (no app chrome). Always allowed.
 *   /onboarding       → bare. Require auth (→ /login). If already onboarded → /dashboard.
 *   /join, /play/*    → bare standalone (student/game surfaces). Allowed.
 *   everything else   → full app chrome. Require auth (→ /login). If not
 *                       onboarded → /onboarding.
 *
 * While auth is still loading we show a tiny splash so we never flash the
 * wrong layout (e.g. the dashboard chrome before a redirect to /login).
 */
const PUBLIC_ROUTES = new Set(['/', '/login']);

function isStandalone(pathname) {
  return pathname === '/join'
    || pathname.startsWith('/join/')
    || pathname.startsWith('/play/');
}

export default function ChromeGate({ children }) {
  const pathname = usePathname() || '';
  const router = useRouter();
  const { teacher, loading, authed } = useAuth();

  const isPublic = PUBLIC_ROUTES.has(pathname);
  const isOnboarding = pathname === '/onboarding';
  const standalone = isStandalone(pathname);

  useEffect(() => {
    if (loading) return; // wait for /me

    // Onboarding route: must be authed; bounce out if already done.
    if (isOnboarding) {
      if (!authed) { router.replace('/login'); return; }
      if (teacher?.onboarding_complete) { router.replace('/dashboard'); return; }
      return;
    }

    // Public + standalone routes: no gating.
    if (isPublic || standalone) return;

    // App routes: require auth, then require completed onboarding.
    if (!authed) { router.replace('/login'); return; }
    if (!teacher?.onboarding_complete) { router.replace('/onboarding'); return; }
  }, [loading, authed, teacher, isPublic, isOnboarding, standalone, pathname, router]);

  // Splash while we resolve identity on protected routes (avoid layout flash).
  if (loading && !isPublic && !standalone) {
    return (
      <div className="min-h-screen flex items-center justify-center"
        style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
        <div className="text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>Loading…</div>
      </div>
    );
  }

  // Bare routes (public, onboarding, standalone) render children with no chrome.
  if (isPublic || isOnboarding || standalone) {
    return <>{children}</>;
  }

  // Full app chrome for authenticated app routes.
  return (
    <>
      <Sidebar />
      <MainContentShell>
        <AppShell>{children}</AppShell>
      </MainContentShell>
      <ChatSidebar />
    </>
  );
}
