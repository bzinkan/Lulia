'use client';

import { useEffect, useState } from 'react';
import { KeyRound } from 'lucide-react';
import { apiFetch, setAuthToken } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { apiDetail } from '@/components/AuthCard';

const input = 'w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none';
const button = 'inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50';
const primary = 'rounded-xl bg-orange-600 px-4 py-2 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50';

/**
 * Settings > Password. A teacher with a password changes it here (other devices are
 * signed out). A Google-only teacher can add one through an emailed link, because a
 * session alone should not be enough to add a second way in.
 */
export default function PasswordSettings() {
  const { teacher, refresh } = useAuth();
  const [enabled, setEnabled] = useState(null);
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    let active = true;
    apiFetch('/api/v1/auth/providers')
      .then((p) => { if (active) setEnabled(Boolean(p?.password)); })
      .catch(() => { if (active) setEnabled(false); });
    return () => { active = false; };
  }, []);

  if (!enabled || !teacher) return null;

  async function change(e) {
    e.preventDefault();
    setError(''); setNotice('');
    if (next !== confirm) { setError("The two new passwords don't match."); return; }
    setBusy(true);
    try {
      const res = await apiFetch('/api/v1/auth/password/change', {
        method: 'POST',
        body: JSON.stringify({ current_password: current, new_password: next }),
      });
      setAuthToken(res.access_token);
      await refresh();
      setCurrent(''); setNext(''); setConfirm('');
      setNotice('Password changed. Any other device signed in to your account has been signed out.');
    } catch (err) {
      setError(apiDetail(err, "We couldn't change your password. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  async function emailLink() {
    setError(''); setNotice('');
    setBusy(true);
    try {
      await apiFetch('/api/v1/auth/password/forgot', {
        method: 'POST',
        body: JSON.stringify({ email: teacher.email, origin: window.location.origin }),
      });
      setNotice(`We've sent a link to ${teacher.email}. It works for 60 minutes.`);
    } catch (err) {
      setError(apiDetail(err, "We couldn't send the link. Please try again in a minute."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mb-6 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="password-heading">
      <div className="mb-4 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-50">
          <KeyRound className="h-5 w-5 text-orange-500" aria-hidden />
        </div>
        <div>
          <h2 id="password-heading" className="font-serif text-lg font-semibold text-gray-900">Password</h2>
          <p className="text-sm text-gray-500">
            {teacher.has_password
              ? `Sign in with ${teacher.email} and your password${teacher.signs_in_with_google ? ', or with Google' : ''}.`
              : 'You sign in with Google. Add a password to also sign in with your email.'}
          </p>
        </div>
      </div>

      {notice && <p role="status" className="mb-3 text-sm text-green-700">{notice}</p>}
      {error && <p role="alert" className="mb-3 text-sm text-red-600">{error}</p>}

      {teacher.has_password ? (
        <form onSubmit={change} className="grid max-w-sm gap-3">
          <input type="email" value={teacher.email} readOnly autoComplete="username" hidden />
          <label className="grid gap-1 text-sm text-gray-700">
            Current password
            <input className={input} type="password" required maxLength={256} autoComplete="current-password"
              value={current} onChange={(e) => setCurrent(e.target.value)} />
          </label>
          <label className="grid gap-1 text-sm text-gray-700">
            New password
            <input className={input} type="password" required minLength={8} maxLength={72} autoComplete="new-password"
              placeholder="At least 8 characters" value={next} onChange={(e) => setNext(e.target.value)} />
          </label>
          <label className="grid gap-1 text-sm text-gray-700">
            New password again
            <input className={input} type="password" required minLength={8} maxLength={72} autoComplete="new-password"
              value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className={primary} disabled={busy}>Change password</button>
            <button type="button" className="text-sm font-medium text-gray-500 underline hover:text-gray-700" disabled={busy} onClick={emailLink}>
              Forgot it? Email me a link
            </button>
          </div>
        </form>
      ) : (
        <button type="button" className={button} disabled={busy} onClick={emailLink}>
          Email me a link to set a password
        </button>
      )}
    </section>
  );
}
