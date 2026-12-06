'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { apiFetch, setAuthToken } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { dashboardReturn } from '@/lib/browserReturn.mjs';
import { workspaceHome } from '@/lib/studio.mjs';
import AuthCard, { Field, FormError, Notice, SubmitButton, apiDetail, apiStatus, linkStyle } from '@/components/AuthCard';

/**
 * The emailed link lands here with its token in the URL fragment (#token=...), which no
 * server ever sees. The page takes it out of the address bar at once, checks it, and
 * then asks for the new password.
 */
export default function ResetPasswordPage() {
  const router = useRouter();
  const { refresh } = useAuth();
  const token = useRef('');
  const started = useRef(false);
  const [state, setState] = useState('checking'); // checking | ready | expired | missing
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    token.current = new URLSearchParams(window.location.hash.slice(1)).get('token') || '';
    // Take the token out of the address bar and history before doing anything with it.
    window.history.replaceState(null, '', window.location.pathname);
    if (!token.current) { setState('missing'); return; }
    apiFetch('/api/v1/auth/password/reset/check', {
      method: 'POST',
      body: JSON.stringify({ token: token.current }),
    })
      .then((res) => {
        if (res?.valid) { setEmail(res.email || ''); setState('ready'); }
        else setState('expired');
      })
      .catch(() => setState('expired'));
  }, []);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    if (password !== confirm) { setError("The two passwords don't match."); return; }
    setBusy(true);
    try {
      const res = await apiFetch('/api/v1/auth/password/reset', {
        method: 'POST',
        body: JSON.stringify({ token: token.current, password }),
      });
      setAuthToken(res.access_token);
      const me = await refresh();
      router.replace(me?.onboarding_complete ? dashboardReturn(workspaceHome(me)) : '/onboarding');
    } catch (err) {
      if (apiStatus(err) === 410) { setState('expired'); return; }
      setError(apiDetail(err, "We couldn't save that password. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  if (state === 'checking') {
    return (
      <AuthCard subtitle="Checking your link…">
        <div className="h-11 rounded-lg animate-pulse" style={{ background: 'var(--border, #E7E5E4)' }} />
      </AuthCard>
    );
  }

  if (state === 'expired' || state === 'missing') {
    return (
      <AuthCard>
        <Notice tone="stop" title={state === 'missing' ? 'Open the link from your email' : 'This link no longer works'}>
          {state === 'missing'
            ? 'This page needs the link we emailed you. Open it again from your email, or ask for a new one.'
            : 'Reset links work once, for 60 minutes. Ask for a new one and use the newest email.'}
        </Notice>
        <div className="flex flex-col gap-2 text-center text-sm">
          <Link href="/forgot-password" className="font-semibold underline" style={linkStyle}>Email me a new link</Link>
          <Link href="/login" className="font-semibold underline" style={linkStyle}>Back to sign in</Link>
        </div>
      </AuthCard>
    );
  }

  return (
    <AuthCard subtitle={email ? `Choose a new password for ${email}.` : 'Choose a new password.'}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-3">
        {/* Lets a password manager save the new password against the right account. */}
        <input type="email" value={email} readOnly autoComplete="username" hidden />
        <Field label="New password">
          <input className="auth-input" type="password" required autoFocus minLength={8} maxLength={72}
            value={password} onChange={e => setPassword(e.target.value)}
            placeholder="At least 8 characters" autoComplete="new-password" />
        </Field>
        <Field label="Type it again">
          <input className="auth-input" type="password" required minLength={8} maxLength={72}
            value={confirm} onChange={e => setConfirm(e.target.value)}
            autoComplete="new-password" />
        </Field>
        <p className="text-xs" style={{ color: 'var(--text-light, #9A8678)' }}>
          Saving signs you out everywhere else.
        </p>
        <FormError>{error}</FormError>
        <SubmitButton busy={busy}>Save and sign in</SubmitButton>
      </form>
    </AuthCard>
  );
}
