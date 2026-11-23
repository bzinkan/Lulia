'use client';

import { useState, useEffect, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { apiFetch, setAuthToken } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { US_STATES } from '@/lib/usStates';
import StateStandardsNote from '@/components/StateStandardsNote';
import GoogleButton from '@/components/GoogleButton';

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

const TONES = {
  wait: { background: '#FBF3DD', color: '#7A5B12', border: '1px solid #EBD79B' },
  stop: { background: '#FBEAE5', color: '#9C3F29', border: '1px solid #F0C8BB' },
  info: { background: '#EAF3EF', color: '#3E6B59', border: '1px solid #C6DED3' },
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
    if (searchParams.get('mode') === 'register') setMode('register');
  }, [searchParams]);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null); setBusy(true);
    try {
      const path = mode === 'login' ? '/api/v1/auth/login' : '/api/v1/auth/register';
      const body = mode === 'login'
        ? { email: email.trim(), password }
        : { email: email.trim(), password, name: name.trim(), state_code: stateCode || null };
      const res = await apiFetch(path, { method: 'POST', body: JSON.stringify(body) });
      if (!res?.access_token) throw new Error('No token in response');
      setAuthToken(res.access_token);
      // Hydrate the auth context and route by onboarding status:
      // new/unfinished accounts go to onboarding, completed ones to the dashboard.
      const me = await refresh();
      router.push(me?.onboarding_complete ? '/dashboard' : '/onboarding');
    } catch (err) {
      const msg = String(err?.message || 'Authentication failed');
      // Pull a friendlier message out of the FastAPI error body when we can.
      const m = msg.match(/"detail":"([^"]+)"/);
      const detail = m ? m[1] : msg;
      setError(detail === 'account_suspended' ? GOOGLE_OUTCOMES.suspended.body : detail);
    } finally {
      setBusy(false);
    }
  }

  const showGoogle = !!providers?.google;
  const showPassword = !!providers?.password;

  return (
    <div className="min-h-screen flex flex-col items-center justify-center px-4 py-8"
      style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div className="w-full max-w-sm rounded-card p-8"
        style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)',
                 boxShadow: '0 8px 32px rgba(0,0,0,0.08)' }}>
        <h1 className="font-serif text-3xl mb-2" style={{ color: 'var(--coral, #D86C52)' }}>
          Lulia Lesson Lab
        </h1>
        <p className="text-sm mb-6" style={{ color: 'var(--text-mid, #78716C)' }}>
          {mode === 'login' ? 'Welcome back. Sign in to continue.' : 'Create your free teacher account.'}
        </p>

        {outcome && (
          <div role="status" className="rounded-lg p-3 mb-5 text-sm" style={TONES[outcome.tone]}>
            <p className="font-bold mb-0.5">{outcome.title}</p>
            <p>{outcome.body}</p>
          </div>
        )}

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
          <>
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

              {error && (
                <div className="text-sm rounded-md p-2" style={{ background: '#FEF2F2', color: '#B91C1C' }}>
                  {error}
                </div>
              )}

              <button type="submit" disabled={busy}
                className="rounded-lg py-2.5 mt-2 font-semibold text-white"
                style={{ background: 'var(--coral, #D86C52)', opacity: busy ? 0.6 : 1, cursor: busy ? 'not-allowed' : 'pointer' }}>
                {busy ? '…' : (mode === 'login' ? 'Sign in' : 'Create account')}
              </button>
            </form>

          </>
        )}

        {providers && (
          <div className="mt-5 text-center text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>
            {mode === 'login' ? (
              <>New to Lulia?{' '}
                <button onClick={() => { setMode('register'); setError(null); }}
                  className="font-semibold underline" style={{ color: 'var(--coral, #D86C52)' }}>
                  Create an account
                </button>
              </>
            ) : (
              <>Already have an account?{' '}
                <button onClick={() => { setMode('login'); setError(null); }}
                  className="font-semibold underline" style={{ color: 'var(--coral, #D86C52)' }}>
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

        <style jsx>{`
          .auth-input {
            width: 100%;
            border: 1px solid var(--border, #E7E5E4);
            background: white;
            border-radius: 10px;
            padding: 10px 12px;
            font-size: 14px;
            outline: none;
            font-family: inherit;
            color: var(--text-dark, #1C1917);
          }
          .auth-input:focus {
            border-color: var(--coral, #D86C52);
            box-shadow: 0 0 0 3px rgba(216,108,82,0.12);
          }
        `}</style>
      </div>
      <div className="mt-5 flex gap-4 text-xs" style={{ color: 'var(--text-light, #9A8678)' }}>
        <Link href="/" className="hover:underline">Home</Link>
        <Link href="/privacy" className="hover:underline">Privacy</Link>
        <Link href="/terms" className="hover:underline">Terms</Link>
      </div>
    </div>
  );
}


function Field({ label, children }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-bold uppercase tracking-wider"
        style={{ color: 'var(--text-mid, #78716C)' }}>
        {label}
      </span>
      {children}
    </label>
  );
}
