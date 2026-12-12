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

// Retained product surfaces that should not be reachable in launch mode.
// They stay in the repo and come back when LULIA_PRODUCT_MODE=full.
// Deliberately NOT listed: '/admin' (the super-admin console has its own auth
// and must stay reachable in every mode) and '/accommodations' (a launch
// surface, linked from AccountMenu and listed in the README).
// '/calendar' left this list in Phase 50: the teacher's week is a launch surface.
const FULL_ONLY_PREFIXES = [
  '/analytics', '/clips', '/community', '/design',
  '/forms', '/interactive', '/my-uploads', '/prebuilt', '/slides', '/videos',
];

export function isFullOnlyRoute(pathname = '') {
  return FULL_ONLY_PREFIXES.some(p => pathname === p || pathname.startsWith(p + '/'));
}

// Older pages a newer one took the place of. In launch mode an old bookmark or a typed address opens the page that
// replaced it (Phase 141: the old planner and the old one-shot form still opened, with flows the launch product
// dropped). In full mode they open as before: the planner is kept with the surfaces that come back with it.
const LAUNCH_REPLACED = {
  '/planner': '/next-week',
  '/assignments/new': '/create',
};

export function launchReplacement(pathname = '') {
  return LAUNCH_REPLACED[pathname.replace(/\/+$/, '')] || null;
}

// Prefixes that put the teacher "inside an environment" (feature sidebar shown).
const CLASS_SCOPED_PREFIXES = [
  '/dashboard', '/curriculum', '/next-week', '/planner', '/print-go', '/calendar',
  '/interactive', '/prebuilt', '/community', '/my-uploads', '/videos',
  '/analytics', '/grades', '/assignments', '/library', '/clips',
  '/grading', '/slides', '/forms', '/design',
  // A class's own games (Phase 152). Not the shelved live games: /join and /play stay as they were.
  '/games',
];

export function isClassScopedRoute(pathname = '') {
  return CLASS_SCOPED_PREFIXES.some(p => pathname === p || pathname.startsWith(p + '/'));
}

// Routes that show the feature sidebar but do NOT require an active class.
// The Create page asks grade and subject in the chat and offers to save them
// as a class, so a teacher who skipped the onboarding class step can still work.
// /classes lists every class's folder and offers to add one when there are none.
const CLASS_OPTIONAL_PREFIXES = ['/create', '/classes', '/grades/optionc', '/grades/score-table'];

export function isClassOptionalRoute(pathname = '') {
  return CLASS_OPTIONAL_PREFIXES.some(p => pathname === p || pathname.startsWith(p + '/'));
}
