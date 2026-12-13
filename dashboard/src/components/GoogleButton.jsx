'use client';
import GoogleIcon from '@/components/GoogleIcon';
import { API_BASE } from '@/lib/api';

export function googleStartUrl() {
  const origin = typeof window === 'undefined' ? '' : window.location.origin;
  return `${API_BASE}/api/v1/auth/google/start?origin=${encodeURIComponent(origin)}`;
}

/** Follows Google's sign-in button rules: white, the four-colour G, and this wording. */
export default function GoogleButton({ label = 'Continue with Google' }) {
  return (
    <a
      href={googleStartUrl()}
      className="flex items-center justify-center gap-3 w-full rounded-lg py-2.5 px-4 text-sm font-semibold transition-colors hover:bg-[#F8F9FA]"
      style={{ background: '#FFFFFF', color: '#1F1F1F', border: '1px solid #747775' }}
    >
      <GoogleIcon product="google" />
      {label}
    </a>
  );
}
