'use client';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { useAuth } from './AuthContext';
import { ClassProvider } from './ClassContext';
import AppChrome from './AppChrome';
import { isAdminRoute, isFullOnlyRoute, isStandaloneRoute } from '@/lib/routeModes';
import { fetchProductMode, isFullProduct } from '@/lib/productMode';
import { dashboardReturn, rememberBrowserReturn } from '@/lib/browserReturn.mjs';

/**
 * Decides BOTH what chrome renders and whether the user is allowed on a route.
 *
 *   /, /login, /auth/done, /forgot-password, /reset-password, /privacy, /terms
 *                     → public, bare (no app chrome). Always allowed.
 *   /onboarding       → bare. Require auth (→ /login). If already onboarded → /dashboard.
 *   /join, /play/*    → bare standalone (student/game surfaces). Allowed.
 *   everything else   → full app chrome. Require auth (→ /login). If not
 *                       onboarded → /onboarding. /admin skips onboarding: a super
 *                       admin need not be a teacher.
 *
 * While auth is still loading we show a tiny splash so we never flash the
 * wrong layout (e.g. the dashboard chrome before a redirect to /login).
 */
const PUBLIC_ROUTES = new Set([
  '/', '/login', '/auth/done', '/forgot-password', '/reset-password', '/privacy', '/terms',
]);

export default function ChromeGate({ children }) {
  const pathname = usePathname() || '';
  const router = useRouter();
  const { teacher, loading, authed } = useAuth();
  const [productMode, setProductMode] = useState(null);

  const isPublic = PUBLIC_ROUTES.has(pathname);
  const isOnboarding = pathname === '/onboarding';
  const standalone = isStandaloneRoute(pathname);
  const fullOnly = isFullOnlyRoute(pathname);
  const modeResolved = productMode !== null;

  useEffect(() => {
    let active = true;
    fetchProductMode().then((mode) => {
      if (active) setProductMode(mode);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (loading) return; // wait for /me
    if (fullOnly && !modeResolved) return; // wait for /config before deciding
    if (fullOnly && !isFullProduct(productMode)) {
      router.replace(isPublic || standalone ? '/' : '/dashboard');
      return;
    }

    // Onboarding route: must be authed; bounce out if already done.
    if (isOnboarding) {
      if (!authed) { router.replace('/login'); return; }
      if (teacher?.onboarding_complete) { router.replace(dashboardReturn()); return; }
      return;
    }

    // Public + standalone routes: no gating.
    if (isPublic || standalone) return;

    // App routes: require auth, then require completed onboarding.
    if (pathname === '/dashboard' && (!authed || !teacher?.onboarding_complete)) rememberBrowserReturn(window.location.search);
    if (!authed) { router.replace('/login'); return; }
    if (!teacher?.onboarding_complete && !isAdminRoute(pathname)) { router.replace('/onboarding'); return; }
  }, [loading, authed, teacher, isPublic, isOnboarding, standalone, pathname, router, fullOnly, modeResolved, productMode]);

  // Splash while we resolve identity on protected routes (avoid layout flash).
  if ((loading && !isPublic && !standalone) || (fullOnly && !modeResolved)) {
    return (
      <div className="min-h-screen flex items-center justify-center"
        style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
        <div className="text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>Loading…</div>
      </div>
    );
  }

  if (fullOnly && modeResolved && !isFullProduct(productMode)) {
    return null;
  }

  // Bare routes (public, onboarding, standalone) render children with no chrome.
  if (isPublic || isOnboarding || standalone) {
    return <>{children}</>;
  }

  // Authenticated app routes: hoist the single ClassProvider above the chrome so
  // both the Sidebar and AppChrome's decider can read the active environment.
  return (
    <ClassProvider>
      <AppChrome>{children}</AppChrome>
    </ClassProvider>
  );
}
