'use client';

import GoogleIcon from '@/components/GoogleIcon';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import GoogleSettings from '@/components/integrations/GoogleSettings';
import PasswordSettings from '@/components/PasswordSettings';
import ReaderSetup from '@/components/bookmarks/ReaderSetup';
import StateSetting from '@/components/settings/StateSetting';
import ArchivedClasses from '@/components/settings/ArchivedClasses';
import FeedbackCard from '@/components/settings/FeedbackCard';
import { useAuth } from '@/components/AuthContext';
import { ClassPrintSize, ClassWorksheetColumns, ClassSlideIntro, ClassSlideSpace } from '@/components/ClassAnswerSpace';
import { useClassContext } from '@/components/ClassContext';
import { apiFetch } from '@/lib/api';
import { integrationError } from '@/lib/integrationHandoff.mjs';

/**
 * Settings: who is signed in, and the Google connections when the server has them
 * switched on. Connecting happens where it is used (Save to Google Drive, Make a
 * Google Form, Send to Classroom); this page lists what is connected and lets the
 * teacher disconnect it. Reader setup includes an optional school fallback.
 * The teacher changes their state here and restores an archived class (Phase 141),
 * and tells Lulia what to fix or add on the Feedback card (Phase 209).
 */
export default function SettingsPage() {
  const { teacher } = useAuth();
  const { activeClass } = useClassContext();
  const [legacyConnected, setLegacyConnected] = useState(false);
  const [legacyNotice, setLegacyNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    apiFetch('/api/v1/classroom/status', { signal: controller.signal })
      .then((google) => { if (!controller.signal.aborted) setLegacyConnected(Boolean(google?.connected)); })
      .catch(() => {});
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

  const rows = [
    ['Name', teacher?.name],
    ['Email', teacher?.email],
    ['School', teacher?.school_name],
  ].filter(([, value]) => value);

  return (
    <div className="max-w-[1040px] mx-auto px-4 py-6 sm:p-8 break-words">
      <header className="mb-6">
        <h1 className="font-serif text-2xl font-semibold text-gray-900">Settings</h1>
        <p className="mt-1 text-sm text-gray-500">Your account and connected apps</p>
      </header>
      <section className="mb-6 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="account-heading">
        <h2 id="account-heading" className="font-serif text-xl text-gray-900">Account</h2>
        <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[120px_1fr]">
          {rows.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="font-semibold text-gray-500">{label}</dt>
              <dd className="text-gray-800">{value}</dd>
            </div>
          ))}
          <div className="contents">
            <dt className="font-semibold text-gray-500">State</dt>
            <dd className="text-gray-800"><StateSetting /></dd>
          </div>
          <div className="contents">
            <dt className="font-semibold text-gray-500">Workspace</dt>
            <dd className="text-gray-800"><Link href="/studio" className="font-semibold underline underline-offset-2">
              {teacher?.workspace_environment === 'high_school' ? 'High School Studio · Manage courses and periods' : 'Set up High School Studio'}
            </Link></dd>
          </div>
        </dl>
      </section>
      <FeedbackCard />
      <ReaderSetup />
      {activeClass && (
        <section className="mb-6 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="worksheet-heading">
          <h2 id="worksheet-heading" className="font-serif text-xl text-gray-900">Worksheets and slides for {activeClass.name}</h2>
          <ClassWorksheetColumns key={`columns-${activeClass.class_id}`} classId={activeClass.class_id}
            saved={activeClass.template_prefs?.worksheet_columns || 'normal'} />
          <ClassPrintSize key={activeClass.class_id} classId={activeClass.class_id}
            saved={activeClass.template_prefs?.worksheet_print_size || 'normal'} />
          <ClassSlideIntro key={`intro-${activeClass.class_id}`} classId={activeClass.class_id}
            saved={activeClass.template_prefs?.student_slide_intro || 'normal'} />
          <ClassSlideSpace key={`slide-space-${activeClass.class_id}`} classId={activeClass.class_id}
            saved={activeClass.template_prefs?.student_slide_space || 'normal'} />
        </section>
      )}
      <ArchivedClasses />
      <PasswordSettings />
      <GoogleSettings />
      {(legacyConnected || legacyNotice) && (
        <section className="mb-6 rounded-card border border-gray-200 bg-white p-6">
          <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-gray-900">
            <GoogleIcon product="google" /> Previous Google connection
          </h2>
          {legacyConnected && (
            <>
              <p className="my-2 text-sm text-gray-600">Lulia no longer uses this connection. Disconnect it here.</p>
              <button type="button" onClick={disconnectLegacy} className="rounded-xl border border-gray-200 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50">Disconnect previous connection</button>
            </>
          )}
          {legacyNotice && <p role="status" className="mt-2 text-sm text-gray-700">{legacyNotice}</p>}
        </section>
      )}
    </div>
  );
}
