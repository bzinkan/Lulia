'use client';

import { useEffect, useState } from 'react';
import { CheckCircle, ExternalLink, Palette } from 'lucide-react';
import GoogleSettings from '@/components/integrations/GoogleSettings';
import PasswordSettings from '@/components/PasswordSettings';
import { API_BASE, apiFetch } from '@/lib/api';
import { integrationError } from '@/lib/integrationHandoff.mjs';

export default function SettingsPage() {
  const [canvaConnected, setCanvaConnected] = useState(false);
  const [legacyConnected, setLegacyConnected] = useState(false);
  const [loading, setLoading] = useState(true);
  const [canvaNotice, setCanvaNotice] = useState('');
  const [legacyNotice, setLegacyNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    const result = new URLSearchParams(window.location.search);
    if (result.get('canva') === 'connected') setCanvaNotice('Canva account connected.');
    Promise.allSettled([apiFetch('/api/v1/classroom/status', options), apiFetch('/api/v1/canva/status', options)])
      .then(([google, canva]) => {
        if (controller.signal.aborted) return;
        if (google.status === 'fulfilled') setLegacyConnected(Boolean(google.value.connected));
        if (canva.status === 'fulfilled') setCanvaConnected(Boolean(canva.value.connected));
        setLoading(false);
      });
    return () => controller.abort();
  }, []);

  async function disconnectLegacy() {
    try {
      await apiFetch('/api/v1/classroom/disconnect', { method: 'POST' });
      setLegacyConnected(false);
      setLegacyNotice('Previous Google connection disconnected.');
    } catch (cause) {
      setLegacyNotice(integrationError(cause).message);
    }
  }

  async function disconnectCanva() {
    try {
      await apiFetch('/api/v1/canva/disconnect', { method: 'POST' });
      setCanvaConnected(false);
      setCanvaNotice('Canva disconnected.');
    } catch {
      setCanvaNotice('Could not disconnect Canva. Try again.');
    }
  }

  return (
    <div>
      <header className="mb-6">
        <h1 className="font-serif text-2xl font-semibold text-gray-900">Settings</h1>
        <p className="mt-1 text-sm text-gray-500">Manage your account and integrations</p>
      </header>
      <PasswordSettings />
      <GoogleSettings />
      {(legacyConnected || legacyNotice) && (
        <section className="mb-6 rounded-card border border-gray-200 bg-white p-6">
          <h2 className="font-serif text-lg font-semibold text-gray-900">Previous Google connection</h2>
          {legacyConnected && (
            <>
              <p className="my-2 text-sm text-gray-600">Connect Drive and Classroom above to use the new options with separate permissions.</p>
              <button type="button" onClick={disconnectLegacy} className="rounded-xl border border-gray-200 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50">Disconnect previous connection</button>
            </>
          )}
          {legacyNotice && <p role="status" className="mt-2 text-sm text-gray-700">{legacyNotice}</p>}
        </section>
      )}
      <section className="mb-6 rounded-card border border-gray-200 bg-white p-6">
        <div className="mb-4 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-50">
            <Palette className="h-5 w-5 text-purple-500" aria-hidden />
          </div>
          <div>
            <h2 className="font-serif text-lg font-semibold text-gray-900">Canva Integration</h2>
            <p className="text-sm text-gray-500">Create professional designs, worksheets, and presentations</p>
          </div>
        </div>
        {canvaNotice && <p role="status" className="mb-3 text-sm text-gray-700">{canvaNotice}</p>}
        {loading ? <div className="h-10 w-40 animate-pulse rounded-xl bg-gray-200" /> : canvaConnected ? (
          <div className="space-y-4">
            <p className="flex items-center gap-2 text-sm font-medium text-green-700"><CheckCircle className="h-5 w-5" aria-hidden />Connected</p>
            <button type="button" onClick={disconnectCanva} className="rounded-xl border border-red-200 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50">
              Disconnect Canva Account
            </button>
          </div>
        ) : (
          <a href={`${API_BASE}/api/v1/canva/auth/start`} className="inline-flex items-center gap-2 rounded-xl bg-purple-600 px-4 py-2 text-sm font-medium text-white hover:bg-purple-700">
            <ExternalLink className="h-4 w-4" aria-hidden /> Connect Canva Account
          </a>
        )}
      </section>
    </div>
  );
}
