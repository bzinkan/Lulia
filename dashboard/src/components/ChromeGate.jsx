'use client';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';
import { useAuth } from './AuthContext';
import { ClassProvider } from './ClassContext';
import AppChrome from './AppChrome';
import { isAdminRoute, isFullOnlyRoute, isStandaloneRoute, launchReplacement } from '@/lib/routeModes';
import { fetchProductMode, isFullProduct } from '@/lib/productMode';
import { workspaceHome } from '@/lib/studio.mjs';
import { readerAccessQuery, readerSite } from '@/lib/readerLaunch.mjs';
import { dashboardReturn, rememberBrowserReturn, rememberReaderGuide } from '@/lib/browserReturn.mjs';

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

/** Lulia did not answer. The teacher is still signed in, and nothing was lost. */
function Unreachable({ onRetry }) {
  const [trying, setTrying] = useState(false);
  async function again() {
    setTrying(true);
    try { await onRetry(); } finally { setTrying(false); }
  }
  return (
    <div className="min-h-screen flex items-center justify-center px-6" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div role="alert" className="max-w-md text-center">
        <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark, #3D3229)' }}>Lulia couldn&apos;t be reached</h1>
        <p className="mt-2 text-[14px]" style={{ color: 'var(--text-mid, #78716C)' }}>
          You are still signed in and your work is saved. Check your connection, then try again.
        </p>
        <button type="button" onClick={again} disabled={trying}
          className="action-primary mt-4 rounded-xl px-5 py-2.5 text-[14px] font-bold disabled:opacity-60">
          {trying ? 'Trying…' : 'Try again'}
        </button>
      </div>
    </div>
  );
}

function ReaderAccessNotice({ onboarding }) {
  const site = readerSite(useSearchParams()?.get('reader'));
  if (!site) return null;
  return (
    <p role="status" className="bg-[var(--warm-card)] px-4 py-3 text-center text-sm text-[var(--text-dark)]">
      {onboarding ? 'Finish setting up your account' : 'Sign in to Lulia'}, then return to your {site} tab
      and click {['score report', 'video', 'reading or lesson'].includes(site) ? 'the Lulia Reader icon' : 'the same Lulia icon or bookmark'} again.
    </p>
  );
}

export default function ChromeGate({ children }) {
  const pathname = usePathname() || '';
  const router = useRouter();
  const { teacher, loading, authed, unreachable, refresh } = useAuth();
  const [productMode, setProductMode] = useState(null);

  const isPublic = PUBLIC_ROUTES.has(pathname);
  const isOnboarding = pathname === '/onboarding';
  const standalone = isStandaloneRoute(pathname);
  // A page a newer one replaced waits for the product mode like a full-only page, then opens its replacement.
  const replacement = launchReplacement(pathname);
  const fullOnly = isFullOnlyRoute(pathname) || !!replacement;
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
      router.replace(replacement || (isPublic || standalone ? '/' : '/dashboard'));
      return;
    }

    // Lulia did not answer when asked who is signed in. That is not a sign-out: say so and wait (Phase 141).
    if (unreachable && !isPublic && !standalone) return;

    // Onboarding route: must be authed; bounce out if already done.
    if (isOnboarding) {
      if (!authed) { router.replace('/login'); return; }
      if (teacher?.onboarding_complete) { router.replace(dashboardReturn(workspaceHome(teacher))); return; }
      return;
    }

    // Public + standalone routes: no gating.
    if (isPublic || standalone) return;

    // App routes: require auth, then require completed onboarding.
    if (pathname === '/dashboard' && (!authed || !teacher?.onboarding_complete)) rememberBrowserReturn(window.location.search);
    if (pathname === '/chrome-extension' && (!authed || !teacher?.onboarding_complete)) rememberReaderGuide();
    const readerQuery = readerAccessQuery(pathname, window.location.hash);
    if (!authed) { router.replace('/login' + readerQuery); return; }
    if (!teacher?.onboarding_complete && !isAdminRoute(pathname)) { router.replace('/onboarding' + readerQuery); return; }
  }, [loading, authed, unreachable, teacher, isPublic, isOnboarding, standalone, pathname, router, fullOnly, replacement, modeResolved, productMode]);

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

  if (unreachable && !isPublic && !standalone) {
    return <Unreachable onRetry={refresh} />;
  }

  if (isOnboarding && (!authed || teacher?.onboarding_complete)) return null;

  // Bare routes (public, onboarding, standalone) render children with no chrome.
  if (isPublic || isOnboarding || standalone) {
    return <>
      {(pathname === '/login' || isOnboarding) && (
        <Suspense fallback={null}><ReaderAccessNotice onboarding={isOnboarding} /></Suspense>
      )}
      {children}
    </>;
  }

  // Do not mount protected pages or start requests while redirecting.
  if (!authed || (!teacher?.onboarding_complete && !isAdminRoute(pathname))) return null;

  // Authenticated app routes: hoist the single ClassProvider above the chrome so
  // both the Sidebar and AppChrome's decider can read the active environment.
  return (
    <ClassProvider key={teacher.teacher_id}>
      <AppChrome>{children}</AppChrome>
    </ClassProvider>
  );
}
