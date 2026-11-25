'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import AuthCard, {
  FORGOT_EMAIL_KEY, Field, FormError, Notice, SubmitButton, apiDetail, linkStyle,
} from '@/components/AuthCard';

/** Ask for a reset link. The answer never says whether the address has an account. */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [sentTo, setSentTo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // The address typed on the sign-in page, if any (never passed in the URL).
  useEffect(() => {
    try {
      const given = window.sessionStorage.getItem(FORGOT_EMAIL_KEY);
      window.sessionStorage.removeItem(FORGOT_EMAIL_KEY);
      if (given) setEmail(given);
    } catch { /* private mode */ }
  }, []);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null); setBusy(true);
    try {
      await apiFetch('/api/v1/auth/password/forgot', {
        method: 'POST',
        body: JSON.stringify({ email: email.trim(), origin: window.location.origin }),
      });
      setSentTo(email.trim());
    } catch (err) {
      setError(apiDetail(err, "We couldn't send the link. Please try again in a minute."));
    } finally {
      setBusy(false);
    }
  }

  if (sentTo) {
    return (
      <AuthCard subtitle="Check your email.">
        <Notice tone="info" title="Link on its way">
          If <strong>{sentTo}</strong> has a Lulia account, we've sent it a link to choose a new password.
          The link works for 60 minutes.
        </Notice>
        <p className="text-sm mb-5" style={{ color: 'var(--text-mid, #78716C)' }}>
          Nothing in a few minutes? Check your spam folder, or make sure this is the address you signed up with.
        </p>
        <div className="flex flex-col gap-2 text-center text-sm">
          <button type="button" onClick={() => setSentTo(null)} className="font-semibold underline" style={linkStyle}>
            Try a different email
          </button>
          <Link href="/login" className="font-semibold underline" style={linkStyle}>Back to sign in</Link>
        </div>
      </AuthCard>
    );
  }

  return (
    <AuthCard subtitle="Forgot your password? Enter your email and we'll send you a link to choose a new one.">
      <form onSubmit={handleSubmit} className="flex flex-col gap-3">
        <Field label="Email">
          <input className="auth-input" type="email" required autoFocus maxLength={254}
            value={email} onChange={e => setEmail(e.target.value)}
            placeholder="you@school.edu" autoComplete="email" />
        </Field>
        <FormError>{error}</FormError>
        <SubmitButton busy={busy}>Email me a link</SubmitButton>
      </form>
      <div className="mt-5 text-center text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>
        Remembered it?{' '}
        <Link href="/login" className="font-semibold underline" style={linkStyle}>Sign in</Link>
      </div>
    </AuthCard>
  );
}
