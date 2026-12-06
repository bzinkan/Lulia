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

/** The class list could not be read: say so, and never show the page a teacher with no classes would get. */
function ClassesFailed({ onRetry }) {
  return (
    <div className="min-h-screen flex items-center justify-center px-6" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div role="alert" className="max-w-[420px] text-center">
        <h1 className="font-serif text-[22px] mb-2" style={{ color: 'var(--text-dark)' }}>Lulia couldn&apos;t load your classes</h1>
        <p className="text-[14px] mb-5" style={{ color: 'var(--text-mid)', lineHeight: 1.5 }}>
          Your classes and everything in them are still saved. Check your connection, then try again.
        </p>
        <button type="button" onClick={onRetry} className="action-primary px-5 py-2.5 rounded-xl text-[14px] font-bold">Try again</button>
      </div>
    </div>
  );
}

export default function AppChrome({ children }) {
  const pathname = usePathname() || '';
  const router = useRouter();
  const { activeClass, classes, environment, loading, classesFailed, loadClasses } = useClassContext();

  const scoped = isClassScopedRoute(pathname);
  const admin = isAdminRoute(pathname);
  // Class-optional routes (/create) get the environment chrome with or without
  // a class; the page itself handles the class-less case.
  const optional = isClassOptionalRoute(pathname);
  // Pages that are about the teacher's classes cannot be drawn without the list (Phase 141). Settings and Billing can.
  const studio = environment === 'high_school';
  const failed = classesFailed && !admin && (scoped || optional || pathname === PICKER_ROUTE || pathname === '/studio');
  const folderId = pathname.startsWith('/classes/') ? pathname.split('/')[2] : null;
  const needsStudio = studio && (pathname === PICKER_ROUTE || pathname === '/classes'
    || (folderId && !classes.some(c => c.class_id === folderId)) || (!activeClass && (optional || scoped)));
  const needsEnv = !failed && (needsStudio || (scoped && !admin && !optional && !activeClass));

  // Class-scoped route with no active environment → send to the picker. Gate on
  // !loading so we don't bounce a valid deep link before the stored class restores.
  useEffect(() => {
    if (loading) return;
    if (needsEnv) {
      if (pathname === '/dashboard') rememberBrowserReturn(window.location.search);
      router.replace(studio ? '/studio' : PICKER_ROUTE);
    }
  }, [loading, needsEnv, pathname, router, studio]);

  if (admin) return <>{children}</>;

  // Splash while classes resolve so we never flash Home chrome before the stored
  // environment restores (this is what delivers auto-enter-last on login).
  if (loading || needsEnv) return <Splash />;

  if (failed) return <ClassesFailed onRetry={loadClasses} />;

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
