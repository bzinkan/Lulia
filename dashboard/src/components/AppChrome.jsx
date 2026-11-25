'use client';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { useClassContext } from './ClassContext';
import Sidebar from './Sidebar';
import LuliaPanel from './lulia/LuliaPanel';
import { BrowserTaskProvider } from './lulia/BrowserTaskContext';
import { LuliaProvider } from './lulia/LuliaContext';
import AppShell from './AppShell';
import HomeTopBar from './HomeTopBar';
import MainContentShell from './MainContentShell';
import { rememberBrowserReturn } from '@/lib/browserReturn.mjs';
import { isClassScopedRoute, isClassOptionalRoute, isAdminRoute, PICKER_ROUTE } from '@/lib/routeModes';

/**
 * Decides the chrome for an authenticated+onboarded teacher:
 *   - /admin: only its own frame. A super admin may have no classes at all.
 *   - Environment mode (a class-scoped route WITH an active environment):
 *     full feature Sidebar + ClassTabBar + content + the Lulia panel.
 *   - Home mode (the /environments picker + global routes, or no active
 *     environment): slim HomeTopBar, no feature sidebar.
 * A class-scoped route hit with NO active environment is bounced to the picker.
 * Renders inside ClassProvider (hoisted in ChromeGate).
 */
function Splash() {
  return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div className="text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>Loading…</div>
    </div>
  );
}

export default function AppChrome({ children }) {
  const pathname = usePathname() || '';
  const router = useRouter();
  const { activeClass, loading } = useClassContext();

  const scoped = isClassScopedRoute(pathname);
  const admin = isAdminRoute(pathname);
  // Class-optional routes (/create) get the environment chrome with or without
  // a class; the page itself handles the class-less case.
  const optional = isClassOptionalRoute(pathname);
  const needsEnv = scoped && !admin && !optional && !activeClass;

  // Class-scoped route with no active environment → send to the picker. Gate on
  // !loading so we don't bounce a valid deep link before the stored class restores.
  useEffect(() => {
    if (loading) return;
    if (needsEnv) {
      if (pathname === '/dashboard') rememberBrowserReturn(window.location.search);
      router.replace(PICKER_ROUTE);
    }
  }, [loading, needsEnv, pathname, router]);

  if (admin) return <>{children}</>;

  // Splash while classes resolve so we never flash Home chrome before the stored
  // environment restores (this is what delivers auto-enter-last on login).
  if (loading || needsEnv) return <Splash />;

  const inEnvironment = optional || (scoped && !!activeClass);

  if (inEnvironment) {
    return (
      <LuliaProvider enabled>
        <BrowserTaskProvider>
          <Sidebar />
          <MainContentShell mode="environment">
            <AppShell>{children}</AppShell>
          </MainContentShell>
          <LuliaPanel />
        </BrowserTaskProvider>
      </LuliaProvider>
    );
  }

  // Home mode: picker + global routes (settings/billing/accommodations/classes).
  return (
    <>
      <HomeTopBar />
      <MainContentShell mode="home">{children}</MainContentShell>
    </>
  );
}
