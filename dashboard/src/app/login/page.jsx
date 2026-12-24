'use client';
import { workspaceHome } from '@/lib/studio.mjs';
import { returnToDashboard } from '@/lib/browserReturn.mjs';
import { registrationStep } from '@/lib/sampleEvents.mjs';

import { useState, useEffect, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { US_STATES } from '@/lib/usStates';
import StateStandardsNote from '@/components/StateStandardsNote';
import GoogleButton from '@/components/GoogleButton';
import AuthCard, {
  FORGOT_EMAIL_KEY, Field, FormError, Notice, SubmitButton, apiDetail, linkStyle,
} from '@/components/AuthCard';

// What a teacher sees after coming back from Google without a session.
const GOOGLE_OUTCOMES = {
  pending: {
    tone: 'wait',
    title: 'Thanks for signing up',
    body: "We're getting your account ready. Please try signing in again soon with the same Google account.",
  },
  declined: { tone: 'stop', title: "We can't open this account", body: 'Please contact Lulia support if you think this is a mistake.' },
  suspended: { tone: 'stop', title: 'This account is paused', body: 'Please contact Lulia support if you think this is a mistake.' },
  conflict: { tone: 'stop', title: 'Account mismatch', body: 'This email is already linked to a different Google account.' },
  cancelled: { tone: 'info', title: 'Sign-in cancelled', body: 'You can try again whenever you like.' },
  error: { tone: 'stop', title: "We couldn't sign you in", body: 'Something went wrong with Google sign-in. Please try again.' },
};

// useSearchParams() requires a Suspense boundary under Next.js 14 static export.
export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}

function LoginInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refresh } = useAuth();
  const [providers, setProviders] = useState(null);
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [stateCode, setStateCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const outcome = GOOGLE_OUTCOMES[searchParams.get('google')] || null;

  useEffect(() => {
    let active = true;
    apiFetch('/api/v1/auth/providers')
      .then((p) => { if (active) setProviders(p); })
      .catch(() => { if (active) setProviders({ google: false, password: true }); });
    return () => { active = false; };
  }, []);

  // Open directly in register mode when arriving from the landing CTA (?mode=register).
  useEffect(() => {
    if (searchParams.get('mode') === 'register') {
      setMode('register');
      registrationStep('register_view');
    }
  }, [searchParams]);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null); setBusy(true);
    try {
      const path = mode === 'login' ? '/api/v1/auth/login' : '/api/v1/auth/register';
      const body = mode === 'login'
        ? { email: email.trim(), password }
        : { email: email.trim(), password, name: name.trim(), state_code: stateCode || null };
      await apiFetch(path, { method: 'POST', body: JSON.stringify(body) });

      // Hydrate the auth context and route by onboarding status:
      // new/unfinished accounts go to onboarding, completed ones to the dashboard.
      const me = await refresh();
      if (me?.onboarding_complete) returnToDashboard(router, workspaceHome(me));
      else router.push('/onboarding');
    } catch (err) {
      const detail = apiDetail(err, 'Sign-in failed. Please try again.');
      setError(detail === 'account_suspended' ? GOOGLE_OUTCOMES.suspended.body : detail);
    } finally {
      setBusy(false);
    }
  }

  function switchMode(next) {
    setMode(next);
    setError(null);
  }

  const showGoogle = !!providers?.google;
  const showPassword = !!providers?.password;

  // Carry a typed address to the next page without putting it in a URL, where history
  // and server logs would keep it.
  function rememberEmail() {
    try { window.sessionStorage.setItem(FORGOT_EMAIL_KEY, email.trim()); } catch { /* private mode */ }
  }

  return (
    <AuthCard subtitle={mode === 'login' ? 'Welcome back. Sign in to continue.' : 'Create your free teacher account.'}>
      {outcome && <Notice tone={outcome.tone} title={outcome.title}>{outcome.body}</Notice>}

      {!providers && <div className="h-11 rounded-lg animate-pulse" style={{ background: 'var(--border, #E7E5E4)' }} />}

      {showGoogle && <GoogleButton label={mode === 'login' ? 'Sign in with Google' : 'Sign up with Google'} />}

      {showGoogle && showPassword && (
        <div className="flex items-center gap-3 my-5 text-[11px] font-bold uppercase tracking-wider"
          style={{ color: 'var(--text-light, #9A8678)' }}>
          <span className="flex-1 h-px" style={{ background: 'var(--border, #E7E5E4)' }} />
          or
          <span className="flex-1 h-px" style={{ background: 'var(--border, #E7E5E4)' }} />
        </div>
      )}

      {showPassword && (
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          {mode === 'register' && (
            <Field label="Your name">
              <input className="auth-input" type="text" required minLength={1} maxLength={120}
                value={name} onChange={e => setName(e.target.value)}
                placeholder="e.g. Sarah Johnson" autoComplete="name" />
            </Field>
          )}
          {mode === 'register' && (
            <Field label="State you teach in">
              <select className="auth-input" required
                value={stateCode} onChange={e => setStateCode(e.target.value)}>
                <option value="" disabled>Select your state…</option>
                {US_STATES.map(([code, label]) => (
                  <option key={code} value={code}>{label}</option>
                ))}
              </select>
              <StateStandardsNote stateCode={stateCode} />
            </Field>
          )}
          <Field label="Email">
            <input className="auth-input" type="email" required
              value={email} onChange={e => setEmail(e.target.value)}
              placeholder="you@school.edu" autoComplete="email" />
          </Field>
          <Field label="Password">
            <input className="auth-input" type="password" required minLength={mode === 'register' ? 8 : 1} maxLength={72}
              value={password} onChange={e => setPassword(e.target.value)}
              placeholder={mode === 'register' ? 'At least 8 characters' : 'Your password'}
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'} />
          </Field>
          {mode === 'login' && (
            <Link href="/forgot-password" onClick={rememberEmail}
              className="self-end -mt-1 text-xs font-semibold hover:underline" style={linkStyle}>
              Forgot password?
            </Link>
          )}

          <FormError>{error}</FormError>

          <SubmitButton busy={busy}>{mode === 'login' ? 'Sign in' : 'Create account'}</SubmitButton>
        </form>
      )}

      {providers && (
        <div className="mt-5 text-center text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>
          {mode === 'login' ? (
            <>New to Lulia?{' '}
              <button type="button" onClick={() => switchMode('register')} className="font-semibold underline" style={linkStyle}>
                Create an account
              </button>
            </>
          ) : (
            <>Already have an account?{' '}
              <button type="button" onClick={() => switchMode('login')} className="font-semibold underline" style={linkStyle}>
                Sign in
              </button>
            </>
          )}
        </div>
      )}

      {providers && (
        <p className="mt-5 text-center text-xs leading-relaxed" style={{ color: 'var(--text-light, #9A8678)' }}>
          By continuing, you agree to our{' '}
          <Link href="/terms" className="underline">Terms</Link> and{' '}
          <Link href="/privacy" className="underline">Privacy Policy</Link>.
        </p>
      )}
    </AuthCard>
  );
}
