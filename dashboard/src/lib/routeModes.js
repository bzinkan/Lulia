// Route-mode helpers shared by ChromeGate / AppChrome / AppShell / MainContentShell.
//
// - standalone  : student/game surfaces that render bare (no app chrome).
// - class-scoped: routes that operate INSIDE a single grade/subject "environment".
//                 They show the feature sidebar and require an active class.
// - admin       : the admin console (keeps its own chrome; sidebar self-hides).
// Everything else authed (e.g. /environments, /settings, /billing) is "global"
// and renders in Home mode (slim top bar, no feature sidebar).

export const PICKER_ROUTE = '/environments';
export const DEFAULT_ENV_ROUTE = '/dashboard';

export function isStandaloneRoute(pathname = '') {
  return pathname === '/join'
    || pathname.startsWith('/join/')
    || pathname.startsWith('/play/');
}

export function isAdminRoute(pathname = '') {
  return pathname === '/admin' || pathname.startsWith('/admin/');
}

// Prefixes that put the teacher "inside an environment" (feature sidebar shown).
const CLASS_SCOPED_PREFIXES = [
  '/dashboard', '/curriculum', '/planner', '/print-go', '/calendar',
  '/interactive', '/prebuilt', '/community', '/my-uploads', '/videos',
  '/analytics', '/grades', '/assignments', '/library', '/clips',
  '/grading', '/slides', '/forms', '/design',
];

export function isClassScopedRoute(pathname = '') {
  return CLASS_SCOPED_PREFIXES.some(p => pathname === p || pathname.startsWith(p + '/'));
}
