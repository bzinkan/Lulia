'use client';

import { useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import { apiFetch } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { workspaceHome } from '@/lib/studio.mjs';
import { returnToDashboard } from '@/lib/browserReturn.mjs';

/** Google sent the browser here with a one-time code in the URL fragment. */
export default function GoogleSignInDone() {
  const router = useRouter();
  const { refresh } = useAuth();
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const code = new URLSearchParams(window.location.hash.slice(1)).get('code');
    // Take the code out of the address bar and history before doing anything with it.
    window.history.replaceState(null, '', window.location.pathname);

    (async () => {
      if (!code) { router.replace('/login?google=error'); return; }
      try {
        await apiFetch('/api/v1/auth/google/exchange', {
          method: 'POST',
          body: JSON.stringify({ code }),
        });

        const me = await refresh();
        if (me?.is_super_admin) returnToDashboard(router, '/admin', { replace: true });
        else if (me?.onboarding_complete) returnToDashboard(router, workspaceHome(me), { replace: true });
        else router.replace('/onboarding');
      } catch (err) {
        const suspended = String(err?.message || '').includes('account_suspended');
        router.replace(`/login?google=${suspended ? 'suspended' : 'error'}`);
      }
    })();
  }, [refresh, router]);

  return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <p role="status" className="text-sm" style={{ color: 'var(--text-mid, #78716C)' }}>Signing you in…</p>
    </div>
  );
}
