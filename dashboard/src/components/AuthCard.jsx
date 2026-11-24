'use client';

import Link from 'next/link';

/** The card every sign-in page sits on: /login, /forgot-password, /reset-password. */
export default function AuthCard({ subtitle, children }) {
  return (
    <div className="lulia-auth min-h-screen flex flex-col items-center justify-center px-4 py-8"
      style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div className="w-full max-w-sm rounded-card p-8"
        style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)',
                 boxShadow: '0 8px 32px rgba(0,0,0,0.08)' }}>
        <h1 className="font-serif text-3xl mb-2" style={{ color: 'var(--coral, #D86C52)' }}>
          Lulia Lesson Lab
        </h1>
        {subtitle && (
          <p className="text-sm mb-6" style={{ color: 'var(--text-mid, #78716C)' }}>{subtitle}</p>
        )}
        {children}
      </div>
      <div className="mt-5 flex gap-4 text-xs" style={{ color: 'var(--text-light, #9A8678)' }}>
        <Link href="/" className="hover:underline">Home</Link>
        <Link href="/privacy" className="hover:underline">Privacy</Link>
        <Link href="/terms" className="hover:underline">Terms</Link>
      </div>
      <style jsx global>{`
        .lulia-auth .auth-input {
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
        .lulia-auth .auth-input:focus {
          border-color: var(--coral, #D86C52);
          box-shadow: 0 0 0 3px rgba(216,108,82,0.12);
        }
      `}</style>
    </div>
  );
}

export function Field({ label, children }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-mid, #78716C)' }}>
        {label}
      </span>
      {children}
    </label>
  );
}

const TONES = {
  wait: { background: '#FBF3DD', color: '#7A5B12', border: '1px solid #EBD79B' },
  stop: { background: '#FBEAE5', color: '#9C3F29', border: '1px solid #F0C8BB' },
  info: { background: '#EAF3EF', color: '#3E6B59', border: '1px solid #C6DED3' },
};

export function Notice({ tone = 'info', title, children }) {
  return (
    <div role="status" className="rounded-lg p-3 mb-5 text-sm" style={TONES[tone] || TONES.info}>
      {title && <p className="font-bold mb-0.5">{title}</p>}
      <div>{children}</div>
    </div>
  );
}

export function FormError({ children }) {
  if (!children) return null;
  return (
    <div role="alert" className="text-sm rounded-md p-2" style={{ background: '#FEF2F2', color: '#B91C1C' }}>
      {children}
    </div>
  );
}

export function SubmitButton({ busy, children }) {
  return (
    <button type="submit" disabled={busy}
      className="rounded-lg py-2.5 mt-2 font-semibold text-white"
      style={{ background: 'var(--coral, #D86C52)', opacity: busy ? 0.6 : 1, cursor: busy ? 'not-allowed' : 'pointer' }}>
      {busy ? '…' : children}
    </button>
  );
}

/** The API's own words from an apiFetch error ("API 400: {\"detail\":\"...\"}"), or a fallback. */
export function apiDetail(err, fallback = 'Something went wrong. Please try again.') {
  const message = String(err?.message || '');
  const body = message.replace(/^API \d+:\s*/, '');
  try {
    const detail = JSON.parse(body)?.detail;
    if (typeof detail === 'string') return detail;
  } catch { /* not JSON */ }
  return fallback;
}

/** The HTTP status from an apiFetch error, or 0. */
export function apiStatus(err) {
  const m = String(err?.message || '').match(/^API (\d+)/);
  return m ? Number(m[1]) : 0;
}

export const linkStyle = { color: 'var(--coral, #D86C52)' };

/** sessionStorage key: the address typed on /login, handed to /forgot-password. */
export const FORGOT_EMAIL_KEY = 'lulia.forgot.email';
