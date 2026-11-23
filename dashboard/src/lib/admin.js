import { getAuthToken } from '@/lib/api';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export function getAdminToken() {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem('admin_token');
}

export function setAdminToken(token) {
  localStorage.setItem('admin_token', token);
}

export function clearAdminToken() {
  localStorage.removeItem('admin_token');
}

/**
 * Turn a fresh Google sign-in into an admin session.
 * Returns 'ok', 'sign_in_required' or 'not_an_admin'.
 */
export async function openAdminSession() {
  const teacherToken = getAuthToken();
  if (!teacherToken) return 'sign_in_required';
  const res = await fetch(`${API_BASE}/api/v1/admin/session`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${teacherToken}` },
  });
  if (res.ok) {
    const data = await res.json();
    setAdminToken(data.token);
    return 'ok';
  }
  return res.status === 401 ? 'sign_in_required' : 'not_an_admin';
}

export async function adminPasswordLogin(email, password) {
  const res = await fetch(`${API_BASE}/api/v1/admin/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  setAdminToken(data.token);
  return true;
}

export async function adminFetch(path, options = {}) {
  const token = getAdminToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-Admin-Token': token || '',
      ...options.headers,
    },
  });
  if (res.status === 401 || res.status === 403) {
    clearAdminToken();
    if (typeof window !== 'undefined') window.location.href = '/admin';
    throw new Error('Admin session expired');
  }
  if (!res.ok) {
    const text = await res.text();
    let message = text;
    try {
      const body = JSON.parse(text);
      message = body.detail || body.error || text;
    } catch { /* plain text */ }
    throw new Error(message);
  }
  return res.json();
}
