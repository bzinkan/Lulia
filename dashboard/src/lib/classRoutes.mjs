// Where a click on a class goes (Phase 129). Each class is its own environment: a click opens the same part of Lulia in
// that class, and a page about one thing of the class before (a sheet, a paper, a stack) is left behind.
import { backLink } from './materialView.mjs';

// Pages that stay where they are and work on whichever class is open: Create keeps a class for each conversation, and the
// bookmark pages hold a live line to the teacher's source tab, which opening them again would cut.
const KEEP_THEIR_PLACE = ['/create', '/curriculum/hmh', '/grades/ixl', '/grades/optionc', '/grades/score-table'];

export function keepsItsPlace(pathname = '') {
  return KEEP_THEIR_PLACE.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

// What of an address says which part of a page is showing. Everything else names something of the class before.
const PART_OF_PAGE = {
  '/calendar': ['week', 'view'],
  '/curriculum': ['tab', 'view'],
  '/grades': ['view'],
  '/next-week': ['week'],
};

function withParams(pathname, search, names) {
  const before = new URLSearchParams(search || '');
  const kept = new URLSearchParams();
  for (const name of names) if (before.has(name)) kept.set(name, before.get(name));
  return kept.size ? `${pathname}?${kept}` : pathname;
}

function folder(classId, search) {
  return withParams(`/classes/${encodeURIComponent(classId)}`, search, ['tab']);
}

/** The address a class opens at when the teacher clicks it from `pathname` + `search`. */
export function classAddress(pathname, search, classId) {
  const path = pathname || '/dashboard';
  if (keepsItsPlace(path)) return path + (search || '');
  if (path === '/classes' || path.startsWith('/classes/')) return folder(classId, search);
  if (path.startsWith('/assignments/') && path !== '/assignments/new') {
    const back = backLink(search);
    if (back.from === 'class') return folder(classId, search);
    if (back.from === 'library') return '/library';
    return back.from ? back.href : '/dashboard';
  }
  if (path === '/dashboard/growth-reports') return `${path}?${new URLSearchParams({ class: classId })}`;
  if (path.startsWith('/grades/') && path !== '/grades/classroom') return '/grades';
  if (path.startsWith('/games/')) return '/games';       // one game of the class before (Phase 152)
  return withParams(path, search, PART_OF_PAGE[path] || []);
}
