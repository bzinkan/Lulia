'use client';

import { useEffect, useState } from 'react';
import { BookOpen, Folder, HardDrive, RefreshCw } from 'lucide-react';
import { useClassContext } from '@/components/ClassContext';
import { googleConnectionMessage, googleJson, googleRequest, pickGoogleDriveItems, startGoogleConnection, takeDraftReturn, takeGoogleReturn } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';

const services = [
  { id: 'drive', name: 'Google Drive', icon: HardDrive, description: 'Choose pacing guides and lesson plans for this class. Review suggestions in Next Week.' },
  { id: 'classroom', name: 'Google Classroom', icon: BookOpen, description: 'Link a Classroom course to a Lulia class for planning and assignment drafts.' },
];

const button = 'inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50';
const primary = 'action-primary rounded-xl px-3 py-2 text-sm font-medium';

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
  const back = takeGoogleReturn(result);
  const draftAssignment = provider === 'classroom' ? takeDraftReturn(result) : null;
  const message = googleConnectionMessage(service, result);
  if (result === 'connected' && back) {
    window.location.replace(back);
    return { message: `${message} Taking you back…`, leaving: true };
  }
  const path = back || (draftAssignment && `/assignments/${draftAssignment}`);
  const label = draftAssignment || result === 'missing_draft_permission' ? 'Return to your material' : 'Go back';
  return { message, back: path ? { path, label } : null };
}

function SourceName({ source }) {
  const url = allowedGoogleUrl(source.url);
  return url
    ? <a className="font-medium underline" href={url} target="_blank" rel="noreferrer">{source.name}</a>
    : <span className="font-medium">{source.name}</span>;
}

function SourceList({ sources, classes, onRemove, onChooseFiles, busy, canChoose }) {
  if (!sources.length) return <p className="text-sm text-gray-500">No sources selected.</p>;
  return (
    <ul className="space-y-2">
      {sources.filter(source => !source.drive_folder_id).map((source) => {
        const folder = source.kind === 'folder';
        const children = folder ? sources.filter(child => child.drive_folder_id === source.id) : [];
        const className = classes.find((item) => item.class_id === source.class_id)?.name ?? 'Class';
        return (
          <li key={source.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-100 pt-2 text-sm">
            <div className="min-w-0">
              {folder && <Folder className="mr-1 inline-block h-4 w-4" aria-label="Folder" />}
              <SourceName source={source} />
              <p className="text-xs text-gray-500">{className}{source.error ? ' · Last check incomplete' : ''}</p>
            </div>
            <button type="button" className={button} disabled={busy} onClick={() => onRemove(source.id)}>Remove</button>
            {folder && (
              <div className="w-full space-y-2">
                {children.length > 0 ? (
                  <details>
                    <summary className="cursor-pointer">{children.length} linked {children.length === 1 ? 'file' : 'files'}</summary>
                    <ul className="ml-5 mt-1 space-y-1">
                      {children.map(child => (
                        <li key={child.id}>
                          <SourceName source={child} />
                          {child.error && <span className="ml-2 text-xs">Last check incomplete</span>}
                          {child.directly_selected && <button type="button" className="ml-2 text-xs underline" disabled={busy} onClick={() => onRemove(child.id)}>Remove individual link</button>}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : <p className="text-gray-600">No planning files linked yet.</p>}
                <button className={button} type="button" disabled={busy || !canChoose} onClick={() => onChooseFiles(source)}>Choose files in this folder</button>
              </div>
            )}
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
  const [backTo, setBackTo] = useState(null);
  const [error, setError] = useState('');
  const selectedClass = classes.some((item) => item.class_id === classId) ? classId : (activeClassId || '');

  async function load(signal) {
    const response = await googleRequest('', { signal });
    if (signal?.aborted) return;
    setProviders(response.providers);
    if (Object.values(response.providers).some((item) => item.status !== 'disconnected')) {
      const data = await googleRequest('/sources', { signal });
      const rows = data.sources || [];
      if (!signal?.aborted) setSources(rows);
      return rows;
    } else {
      setSources([]);
      return [];
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const callback = callbackNotice();
    if (callback) {
      setNotice(callback.message);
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

  function chooseDriveSource(kind, folder) {
    return act('drive', async () => {
      const ids = await pickGoogleDriveItems(kind, folder?.external_id);
      if (!ids.length) return;
      const source = folder || (await googleJson('/drive/sources', 'PUT', {
        class_id: selectedClass, external_id: ids[0],
      })).source;
      // Picker grants per-file access. Refresh rechecks membership in the selected folder on Drive.
      let result;
      try {
        result = await googleRequest('/sources/' + encodeURIComponent(source.id) + '/refresh', { method: 'POST' });
      } catch (cause) {
        await load();
        return 'Source linked. ' + integrationError(cause).message;
      }
      const rows = await load();
      if (result.failed) return 'Source linked. Some content could not be read. Use Refresh now to try again.';
      if (result.skipped) return 'Source linked. A check is in progress. Refresh to see the results.';
      if (folder) {
        const linked = new Set(rows.filter(row => row.drive_folder_id === folder.id).map(row => row.external_id));
        const count = ids.filter(id => linked.has(id)).length;
        if (count < ids.length) return `Found ${count} of ${ids.length} selected files in this folder. Choose files directly inside it.`;
      }
      return source.kind === 'folder' ? 'Folder checked. Its linked files are listed below.' : 'Drive file linked and checked.';
    }, { reload: false });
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
      if (result.skipped) return 'A check is already in progress. Refresh again shortly to see the results.';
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
      <p className="mt-1 text-sm text-gray-500">Google asks for Drive and Classroom permissions separately. Manage your connected accounts here.</p>
      {notice && <p role="status" className="mt-3 text-sm text-gray-700">{notice}</p>}
      {backTo && <a href={backTo.path} className="mt-2 inline-block text-sm font-semibold underline">{backTo.label}</a>}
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
                  {!stored && <p className="text-sm text-gray-500">{id === 'classroom' ? 'Allow access to your courses and classwork, then choose a course.' : 'Not connected.'}</p>}
                  {(!state.connected || reconnect) && (
                    <button className={reconnect ? primary : button} type="button" disabled={Boolean(busy)} onClick={() => act(id, () => startGoogleConnection(id), { reload: false })}>
                      {reconnect ? `Reconnect ${name}` : id === 'classroom' ? 'Allow Classroom access' : `Connect ${name}`}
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
                        <div className="space-y-2">
                          <div className="flex flex-wrap gap-2">
                            <button className={button} type="button" disabled={Boolean(busy) || reconnect || !state.enabled || !selectedClass} onClick={() => chooseDriveSource('file')}>Choose Drive file</button>
                            <button className={button} type="button" disabled={Boolean(busy) || reconnect || !state.enabled || !selectedClass} onClick={() => chooseDriveSource('folder')}>Choose Drive folder</button>
                          </div>
                          <p className="text-xs text-gray-600">Lulia can read Google Docs, the first tab of a Google Sheet, CSVs, and PDFs with selectable text.</p>
                          <p className="text-xs text-gray-600">Linking a folder adds supported files directly inside it that Lulia can already open. Choose more files inside the folder to grant access. Link subfolders separately.</p>
                        </div>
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
                      <SourceList sources={serviceSources} classes={classes} busy={Boolean(busy)} canChoose={state.connected && !reconnect}
                        onChooseFiles={folder => chooseDriveSource('file', folder)} onRemove={(sourceId) => act(id, async () => {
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
