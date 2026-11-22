'use client';

import { useEffect, useState } from 'react';
import { apiFetch, getAuthToken } from '@/lib/api';

// ---------------------------------------------------------------------------
// Worksheet Library client (docs/WORKSHEET_LIBRARY_PLAN.md, Phase 1).
// All calls go to /api/v1/prebuilt-worksheets, which is gated server-side by the
// `worksheet_library` feature flag; the enabled probe is cached per page load so
// the Sidebar and Quick Actions can show/hide their entries cheaply.
// ---------------------------------------------------------------------------

const BASE = '/api/v1/prebuilt-worksheets';

export const TYPE_ORDER = ['worksheet_lesson', 'worksheet_review', 'worksheet_quiz', 'unit_test'];
export const TYPE_LABELS = {
  worksheet_lesson: 'Lesson',
  worksheet_review: 'Review',
  worksheet_quiz: 'Quiz',
  unit_test: 'Unit test',
};
export const TYPE_COLORS = {
  worksheet_lesson: 'var(--teal)',
  worksheet_review: 'var(--sage)',
  worksheet_quiz: 'var(--coral)',
  unit_test: 'var(--warm-brown)',
};
export const BAND_LABELS = {
  'K-2': 'K-2 · picture-rich, word banks',
  '3-5': '3-5 · diagrams and models',
  '6-8': '6-8 · richer diagrams, no picture cards',
  '9-12': '9-12 · mature layout, no word banks',
};

export function gradeLabel(grade) {
  if (grade == null || grade === '') return '';
  const g = String(grade).replace(/^grade\s*/i, '').trim();
  return g.toUpperCase() === 'K' ? 'K' : `Grade ${g}`;
}

export function normalizeGrade(grade) {
  if (grade == null || grade === '') return '';
  const g = String(grade).replace(/^grade\s*/i, '').trim();
  return g.toUpperCase() === 'K' || g === '0' ? 'K' : g;
}

const CODE_PREFIXES = ['CCSS.Math.Content.', 'CCSS.ELA-Literacy.', 'CCSS.Math.', 'CCSS.ELA.', 'CCSS.'];

/** "CCSS.Math.Content.3.NF.A.2" → "3.NF.A.2" (the short form teachers and the catalog use). */
export function normalizeStandardCode(code) {
  const c = String(code || '').trim();
  const lower = c.toLowerCase();
  for (const prefix of CODE_PREFIXES) {
    if (lower.startsWith(prefix.toLowerCase())) return c.slice(prefix.length);
  }
  return c;
}

/** Library page URL preselecting one standard (Phase 2: Print & Go strip, dashboard card). */
export function libraryHrefForStandard(code, { gradeLevel = '' } = {}) {
  const qs = new URLSearchParams({ standard_code: code });
  if (gradeLevel) qs.set('grade_level', normalizeGrade(gradeLevel));
  return `/library/worksheets?${qs.toString()}`;
}

/** Turn `API 403: {"detail": "..."}` into something a teacher can read. */
export function friendlyError(err, fallback = 'Something went wrong.') {
  const text = String(err?.message || err || '');
  const m = text.match(/^API (\d+): (.*)$/s);
  if (!m) return text || fallback;
  try {
    const body = JSON.parse(m[2]);
    const detail = body.detail || body.error;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map(d => d.msg || JSON.stringify(d)).join('; ');
  } catch {
    /* not JSON */
  }
  return m[2] || fallback;
}

let enabledCache = null;
let enabledInflight = null;

export async function fetchWorksheetLibraryEnabled() {
  if (enabledCache !== null) return enabledCache;
  if (!getAuthToken()) return false;
  if (!enabledInflight) {
    enabledInflight = apiFetch(`${BASE}/enabled`)
      .then(res => (enabledCache = Boolean(res?.enabled)))
      .catch(() => (enabledCache = false))
      .finally(() => { enabledInflight = null; });
  }
  return enabledInflight;
}

/** Boolean hook; false until the probe answers. */
export function useWorksheetLibraryEnabled() {
  const [enabled, setEnabled] = useState(enabledCache === true);
  useEffect(() => {
    let on = true;
    fetchWorksheetLibraryEnabled().then(v => { if (on) setEnabled(v); });
    return () => { on = false; };
  }, []);
  return enabled;
}

export function listWorksheets(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== '' && value != null) qs.set(key, String(value));
  });
  return apiFetch(`${BASE}?${qs.toString()}`);
}

export function getFacets() {
  return apiFetch(`${BASE}/facets`);
}

/**
 * Library matches for the standards of the current week's plan (or the next
 * upcoming one): `{ plan, standards: [{ code, short_code, description, matches }], total_matches }`.
 * `plan` is null when there is no plan this week.
 */
export function getWeekMatches(classId) {
  const qs = classId ? `?class_id=${encodeURIComponent(classId)}` : '';
  return apiFetch(`${BASE}/week${qs}`);
}

export function getWorksheet(activityId) {
  return apiFetch(`${BASE}/${encodeURIComponent(activityId)}`);
}

export function previewWorksheet(activityId, variant = 'student') {
  return apiFetch(`${BASE}/${encodeURIComponent(activityId)}/preview`, {
    method: 'POST',
    body: JSON.stringify({ variant }),
  });
}

export function downloadWorksheet(activityId, format = 'pdf') {
  return apiFetch(`${BASE}/${encodeURIComponent(activityId)}/download`, {
    method: 'POST',
    body: JSON.stringify({ format }),
  });
}

export function useWorksheetInClass(activityId, { classId = null, title = null } = {}) {
  return apiFetch(`${BASE}/${encodeURIComponent(activityId)}/use`, {
    method: 'POST',
    body: JSON.stringify({ class_id: classId || null, title: title || null }),
  });
}

/** This class's copy of a shelf sheet, for printing: reused if it already has one. */
export function worksheetCopyForClass(activityId, classId) {
  return apiFetch(`${BASE}/${encodeURIComponent(activityId)}/use`, {
    method: 'POST',
    body: JSON.stringify({ class_id: classId, reuse: true }),
  });
}

/**
 * Open a presigned URL in a new tab without tripping popup blockers: the tab is
 * opened synchronously on the click, then pointed at the URL once it resolves.
 */
export async function openInNewTab(getUrl) {
  const win = typeof window !== 'undefined' ? window.open('about:blank', '_blank') : null;
  try {
    const url = await getUrl();
    if (win) {
      win.opener = null;
      win.location.href = url;
    } else if (typeof window !== 'undefined') {
      window.location.href = url;
    }
  } catch (err) {
    if (win) win.close();
    throw err;
  }
}
