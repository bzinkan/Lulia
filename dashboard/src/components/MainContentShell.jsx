'use client';
import { usePathname } from 'next/navigation';
import { isStandaloneRoute } from '@/lib/routeModes';

/**
 * Wraps <main> and sets the page gutter by chrome mode (passed from AppChrome):
 *   - environment (default): 240px sidebar gutter + mobile top padding.
 *   - home: no sidebar gutter; top padding for the fixed HomeTopBar (h-16).
 * Standalone routes (/join, /play/*) always render full-bleed.
 */
export default function MainContentShell({ children, mode }) {
  const pathname = usePathname() || '';
  let cls;
  if (isStandaloneRoute(pathname)) {
    cls = 'min-h-screen relative z-10';
  } else if (mode === 'home') {
    cls = 'pt-16 min-h-screen relative z-10';
  } else {
    cls = 'md:ml-[240px] pt-14 md:pt-0 min-h-screen relative z-10';
  }
  // The Lulia panel, when docked, takes its width from the page (--lulia-dock).
  const style = mode === 'environment' && !isStandaloneRoute(pathname) ? { marginRight: 'var(--lulia-dock, 0px)' } : undefined;
  const workspace = isStandaloneRoute(pathname) ? null : pathname.split('/')[1];
  return (
    <main className={workspace ? `fieldnotes ${cls}` : cls} style={style} data-workspace={workspace}>
      {children}
    </main>
  );
}
