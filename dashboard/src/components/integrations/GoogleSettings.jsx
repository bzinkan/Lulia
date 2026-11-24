'use client';

import { useEffect, useState } from 'react';
import { BookOpen, HardDrive, RefreshCw } from 'lucide-react';
import Link from 'next/link';
import { useClassContext } from '@/components/ClassContext';
import { googleJson, googleRequest, pickGoogleDriveFile, startGoogleConnection, takeDraftReturn, takeGoogleReturn } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';

const services = [
  { id: 'drive', name: 'Google Drive', icon: HardDrive, description: 'Connect selected pacing guides and teaching files.' },
  { id: 'classroom', name: 'Google Classroom', icon: BookOpen, description: 'Connect courses for planning insights and assignment drafts.' },
];

const button = 'inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50';
const primary = 'rounded-xl bg-orange-600 px-3 py-2 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50';

function callbackNotice() {
  const url = new URL(window.location.href);
  const provider = url.searchParams.get('google_integration');
  const result = url.searchParams.get('google_result');
  const service = services.find((item) => item.id === provider);
  if (!service || !result) return null;
  url.searchParams.delete('google_integration');
  url.searchParams.delete('google_result');
  window.history.replaceState(window.history.state, '', url);
  // Connected from a button somewhere else: go straight back, where the button finishes its job.
  const back = takeGoogleReturn();
  if (result === 'connected' && back) {
    window.location.replace(back);
    return { message: `${service.name} connected. Taking you back…`, leaving: true };
  }
  if (back) return { message: callbackMessage(service, result), back };
  if (result === 'connected') return { message: `${service.name} connected.`, draftAssignment: provider === 'classroom' ? takeDraftReturn() : null };
  if (provider === 'classroom') takeDraftReturn();
  if (result === 'account_mismatch') return { message: 'Choose the same Classroom account to allow assignment drafts.' };
  if (result === 'denied') return { message: `${service.name} access was declined.` };
  if (result === 'blocked') return { message: `Your Google Workspace may block ${service.name} access. Ask your school’s Google administrator to allow Lulia.` };
  return { message: `${service.name} could not connect. Try connecting again.` };
}

function callbackMessage(service, result) {
  if (result === 'denied') return `${service.name} access was declined.`;
  if (result === 'blocked') return `Your Google Workspace may block ${service.name} access. Ask your school’s Google administrator to allow Lulia.`;
  if (result === 'account_mismatch') return 'Choose the same Google account for Drive and Classroom.';
  return `${service.name} could not connect. Try again.`;
}

function SourceList({ sources, classes, onRemove, busy }) {
  if (!sources.length) return <p className="text-sm text-gray-500">No sources selected.</p>;
  return (
    <ul className="space-y-2">
      {sources.map((source) => {
        const url = allowedGoogleUrl(source.url);
        const className = classes.find((item) => item.class_id === source.class_id)?.name ?? 'Class';
        return (
          <li key={source.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-100 pt-2 text-sm">
            <div>
              {url ? <a className="font-medium underline" href={url} target="_blank" rel="noreferrer">{source.name}</a> : <span className="font-medium">{source.name}</span>}
              <p className="text-xs text-gray-500">{className}{source.error ? ' · Using the last available results' : ''}</p>
            </div>
            <button type="button" className={button} disabled={busy} onClick={() => onRemove(source.id)}>Remove</button>
          </li>
        );
      })}
    </ul>
  );
}

export default function GoogleSettings() {
  const { activeClassId, classes } = useClassContext();
  const [providers, setProviders] = useState(null);
  const [sources, setSources] = useState([]);
  const [courses, setCourses] = useState(null);
  const [classId, setClassId] = useState('');
  const [courseId, setCourseId] = useState('');
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [draftAssignment, setDraftAssignment] = useState(null);
  const [backTo, setBackTo] = useState(null);
  const [error, setError] = useState('');
  const selectedClass = classes.some((item) => item.class_id === classId) ? classId : (activeClassId || '');

  async function load(signal) {
    const response = await googleRequest('', { signal });
    if (signal?.aborted) return;
    setProviders(response.providers);
    if (Object.values(response.providers).some((item) => item.status !== 'disconnected')) {
      const data = await googleRequest('/sources', { signal });
      if (!signal?.aborted) setSources(data.sources || []);
    } else {
      setSources([]);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const callback = callbackNotice();
    if (callback) {
      setNotice(callback.message);
      setDraftAssignment(callback.draftAssignment ?? null);
      setBackTo(callback.back ?? null);
      if (callback.leaving) return () => controller.abort();
    }
    load(controller.signal).catch((cause) => {
      if (!controller.signal.aborted) setError(integrationError(cause).message);
    });
    return () => controller.abort();
  }, []);

  async function act(key, operation, { reload = true } = {}) {
    setBusy(key);
    setError('');
    setNotice('');
    try {
      const message = await operation();
      if (reload) await load();
      if (message) setNotice(message);
    } catch (cause) {
      setError(integrationError(cause).message);
    } finally {
      setBusy('');
    }
  }

  function addDriveFile() {
    return act('drive', async () => {
      const fileId = await pickGoogleDriveFile();
      if (!fileId) return;
      await googleJson('/drive/sources', 'PUT', { class_id: selectedClass, external_id: fileId });
      return 'Drive file added.';
    });
  }

  function addCourse() {
    return act('classroom', async () => {
      await googleJson('/classroom/sources', 'PUT', { class_id: selectedClass, external_id: courseId });
      setCourseId('');
      return 'Classroom course linked.';
    });
  }

  function toggleDaily(provider, enabled) {
    return act(provider, async () => {
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
      await googleJson('/' + provider, 'PATCH', { daily_enabled: enabled, timezone });
      return enabled ? 'Daily checks enabled.' : 'Daily checks turned off.';
    });
  }

  function refresh(provider) {
    return act(provider, async () => {
      const result = await googleRequest('/' + provider + '/refresh', { method: 'POST' });
      if (result.failed) return `Checked Google. ${result.failed} source${result.failed === 1 ? '' : 's'} could not refresh.`;
      return 'Sources checked.';
    });
  }

  // Google is switched off on this server: there is nothing to show or connect.
  const offered = providers && Object.values(providers).some((service) => service.enabled);
  if (providers && !offered && !notice) return null;

  return (
    <section className="mb-6 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="integrations-heading">
      <h2 id="integrations-heading" className="font-serif text-xl text-gray-900">Google</h2>
      <p className="mt-1 text-sm text-gray-500">Lulia asks Google for permission the first time you save to Drive, make a Google Form or send to Classroom. What you connected is listed here.</p>
      {notice && <p role="status" className="mt-3 text-sm text-gray-700">{notice}</p>}
      {draftAssignment && <Link href={'/assignments/' + draftAssignment} className="mt-2 inline-block text-sm font-semibold underline">Return to your material</Link>}
      {backTo && <a href={backTo} className="mt-2 inline-block text-sm font-semibold underline">Go back</a>}
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      {!providers && !error && <p className="mt-3 text-sm text-gray-500">Checking Google connections…</p>}
      {providers && offered && (
        <>
          {Object.values(providers).some((service) => service.enabled && service.connected) && (
            <label className="mt-4 block text-sm font-semibold text-gray-700">
              Apply new sources to
              <select className="ml-2 rounded-lg border border-gray-200 p-2 text-sm font-normal" value={selectedClass} onChange={(event) => setClassId(event.target.value)} disabled={Boolean(busy)}>
                <option value="">Choose a class</option>
                {classes.map((item) => <option key={item.class_id} value={item.class_id}>{item.name}</option>)}
              </select>
            </label>
          )}
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            {services.map(({ id, name, icon: Icon, description }) => {
              const state = providers[id];
              if (!state || !state.enabled) return null;
              const serviceSources = sources.filter((source) => source.provider === id);
              const reconnect = ['reconnect', 'reconnect_required', 'expired', 'revoked'].includes(state.status);
              const stored = state.connected || reconnect;
              return (
                <article key={id} className="space-y-3 rounded-xl border border-gray-200 p-4">
                  <div className="flex items-center gap-2">
                    <Icon className="h-5 w-5 text-orange-700" aria-hidden />
                    <h3 className="font-semibold text-gray-900">{name}</h3>
                  </div>
                  <p className="text-sm text-gray-600">{description}</p>
                  {stored && <p className="text-sm font-medium text-gray-800">{state.email}</p>}
                  {stored && <p className="text-xs text-gray-500">Last successful check {state.last_success_at ? new Date(state.last_success_at).toLocaleString() : 'is pending.'}{state.status === 'stale' ? ' Showing the last available results.' : ''}</p>}
                  {!stored && <p className="text-sm text-gray-500">Not connected.</p>}
                  {(!state.connected || reconnect) && (
                    <button className={reconnect ? primary : button} type="button" disabled={Boolean(busy)} onClick={() => act(id, () => startGoogleConnection(id), { reload: false })}>
                      {reconnect ? `Reconnect ${name}` : `Connect ${name}`}
                    </button>
                  )}
                  {stored && (
                    <>
                      <label className="flex items-center gap-2 text-sm font-medium text-gray-700">
                        <input type="checkbox" className="accent-orange-600" checked={state.daily_enabled} disabled={Boolean(busy) || reconnect || !state.enabled} onChange={(event) => toggleDaily(id, event.target.checked)} />
                        Check daily
                      </label>
                      <div className="flex flex-wrap gap-2">
                        <button className={button} type="button" disabled={Boolean(busy) || reconnect || !state.enabled} onClick={() => refresh(id)}><RefreshCw aria-hidden className="h-4 w-4" />Refresh now</button>
                        <button className={button} type="button" disabled={Boolean(busy)} onClick={() => act(id, async () => {
                          const result = await googleRequest('/' + id, { method: 'DELETE' });
                          if (id === 'classroom') setCourses(null);
                          return result.revoked === false
                            ? `${name} disconnected in Lulia. Check your Google account to remove its access from Google.`
                            : `${name} disconnected.`;
                        })}>Disconnect</button>
                      </div>
                      {id === 'drive' && (
                        <button className={button} type="button" disabled={Boolean(busy) || reconnect || !state.enabled || !selectedClass} onClick={addDriveFile}>Choose Drive file</button>
                      )}
                      {id === 'classroom' && !courses && (
                        <button className={button} type="button" disabled={Boolean(busy) || reconnect || !state.enabled || !selectedClass} onClick={() => act(id, async () => {
                          const result = await googleRequest('/classroom/courses');
                          setCourses(result.courses || []);
                        }, { reload: false })}>Choose Classroom course</button>
                      )}
                      {id === 'classroom' && courses && (
                        <div className="flex flex-wrap items-center gap-2">
                          <select aria-label="Classroom course" className="rounded-lg border border-gray-200 p-2 text-sm" value={courseId} onChange={(event) => setCourseId(event.target.value)} disabled={Boolean(busy)}>
                            <option value="">{courses.length ? 'Select a course' : 'No active courses'}</option>
                            {courses.map((course) => <option key={course.id} value={course.id}>{course.name}{course.section ? ` — ${course.section}` : ''}</option>)}
                          </select>
                          <button className={button} type="button" disabled={Boolean(busy) || !courseId || !selectedClass || reconnect || !state.enabled} onClick={addCourse}>Link course</button>
                        </div>
                      )}
                      <SourceList sources={serviceSources} classes={classes} busy={Boolean(busy)} onRemove={(sourceId) => act(id, async () => {
                        await googleRequest('/sources/' + encodeURIComponent(sourceId), { method: 'DELETE' });
                        return 'Source removed.';
                      })} />
                    </>
                  )}
                </article>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
