import { apiFetch } from './api';

/** Server-side elevation of a fresh, verified Google dashboard session. */
export async function openAdminSession() {
  try {
    await apiFetch('/api/v1/admin/session', { method: 'POST' });
    return 'ok';
  } catch (err) {
    return err.status === 401 ? 'sign_in_required' : 'not_an_admin';
  }
}

export async function adminFetch(path, options = {}) {
  try {
    return await apiFetch(path, options);
  } catch (err) {
    if (err.status === 401 || err.status === 403) {
      window.location.replace('/admin');
      throw new Error('Admin access expired');
    }
    throw err;
  }
}
