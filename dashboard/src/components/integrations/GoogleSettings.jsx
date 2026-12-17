'use client';

import GoogleIcon from '@/components/GoogleIcon';
import Link from 'next/link';
import { googleProductForUrl } from '@/lib/googleProducts.mjs';
import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, FileText, Folder, RefreshCw } from 'lucide-react';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import { useLulia } from '@/components/lulia/LuliaContext';
import { apiFetch } from '@/lib/api';
import {
  CLASS_GRADES, CLASS_SUBJECTS, NEW_CLASS, courseTitle, gradeWarning, initialRows, linksBody, newClassesFor, rowProblem, schoolYear,
} from '@/lib/courseLinks';
import {
  classListSummary, connectAndReturn, copyClassLists, googleConnectionMessage, googleJson, googleRequest,
  pickGoogleDriveItems, startGoogleConnection, takeDraftReturn, takeGoogleReturn, takeResume,
} from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';

// Keep the Google product marks and the trademark line under the service cards.
const services = [
  { id: 'drive', name: 'Google Drive', description: 'Choose pacing guides and lesson plans for a class. Review suggestions in Week Plan.' },
  { id: 'classroom', name: 'Google Classroom', description: 'Link your Classroom courses to Lulia classes for planning and assignment drafts.' },
];

const button = 'inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50';
const primary = 'action-primary inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium disabled:opacity-50';
const field = 'rounded-lg border border-gray-200 p-1.5 text-sm';

// An error whose message is already written for the teacher.
class TeacherError extends Error {}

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

function checkedText(source) {
  if (source.error) return 'Last check incomplete';
  if (source.last_success_at) return `Checked ${new Date(source.last_success_at).toLocaleDateString()}`;
  return 'Check pending';
}

const className = (classes, id) => classes.find((item) => item.class_id === id)?.name ?? 'A class you no longer have';

// The files and folders the teacher chose, under the class each was chosen for.
function DriveSources({ sources, classes, recent, onRemove, onChooseFiles, busy, canChoose }) {
  const chosen = sources.filter(source => !source.drive_folder_id);
  if (!chosen.length) return <p className="text-sm text-gray-500">No files or folders chosen yet.</p>;
  const byClass = [...new Set(chosen.map(source => source.class_id))]
    .sort((a, b) => className(classes, a).localeCompare(className(classes, b)));
  return (
    <div className="space-y-3 border-t border-gray-100 pt-3">
      <h4 className="text-sm font-semibold text-gray-900">Chosen for Lulia ({chosen.length})</h4>
      {byClass.map(classId => (
        <div key={classId} className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">{className(classes, classId)}</p>
          <ul className="space-y-2">
            {chosen.filter(source => source.class_id === classId).map((source) => {
              const folder = source.kind === 'folder';
              const children = folder ? sources.filter(child => child.drive_folder_id === source.id) : [];
              const fresh = recent.has(source.id) || children.some(child => recent.has(child.id));
              const empty = folder && !children.length;
              const product = !folder && googleProductForUrl(source.url);
              return (
                <li key={source.id} className={`flex flex-wrap items-center justify-between gap-2 rounded-lg p-2 text-sm ${empty ? 'bg-amber-50' : fresh ? 'bg-green-50' : 'bg-gray-50'}`}>
                  <div className="flex min-w-0 items-start gap-2">
                    {empty
                      ? <span className="mt-0.5 h-4 w-4 shrink-0 rounded-full border-2 border-amber-500" aria-label="Waiting for files" />
                      : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-green-700" aria-label="Chosen" />}
                    {folder ? <Folder className="mt-0.5 h-4 w-4 shrink-0 text-gray-500" aria-label="Folder" />
                      : product ? <GoogleIcon product={product} size={18} />
                        : <FileText className="mt-0.5 h-4 w-4 shrink-0 text-gray-500" aria-label="File" />}
                    <div className="min-w-0">
                      <SourceName source={source} />
                      <p className="text-xs text-gray-500">
                        {fresh ? 'Just chosen · ' : ''}{folder ? `Folder · ${children.length} ${children.length === 1 ? 'file' : 'files'} linked · ` : ''}{checkedText(source)}
                      </p>
                    </div>
                  </div>
                  <button type="button" className={button} disabled={busy} onClick={() => onRemove(source.id)}>Remove</button>
                  {folder && (
                    <div className="w-full space-y-2 pl-12">
                      {children.length > 0 ? (
                        <details open={children.length <= 8}>
                          <summary className="cursor-pointer">{children.length} linked {children.length === 1 ? 'file' : 'files'}</summary>
                          <ul className="ml-5 mt-1 space-y-1">
                            {children.map(child => (
                              <li key={child.id} className="flex flex-wrap items-center gap-x-2">
                                <CheckCircle2 className="h-3.5 w-3.5 text-green-700" aria-label="Linked" />
                                <GoogleIcon product={googleProductForUrl(child.url)} size={16} />
                                <SourceName source={child} />
                                {child.error && <span className="text-xs">Last check incomplete</span>}
                                {child.directly_selected && <button type="button" className="text-xs underline" disabled={busy} onClick={() => onRemove(child.id)}>Remove individual link</button>}
                              </li>
                            ))}
                          </ul>
                        </details>
                      ) : <p className="text-amber-800">Lulia can&apos;t read this folder until you select the files in it.</p>}
                      <button className={empty ? primary : button} type="button" disabled={busy || !canChoose} onClick={() => onChooseFiles(source)}>
                        <GoogleIcon product="drive" size={18} onColor={empty} />
                        {empty ? 'Select files in this folder' : 'Select more files in this folder'}
                      </button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );
}

// Each linked course with the Lulia class it belongs to.
function LinkedCourses({ sources, classes, recent, onRemove, busy }) {
  if (!sources.length) return <p className="text-sm text-gray-500">No courses linked yet.</p>;
  const rows = [...sources].sort((a, b) => a.name.localeCompare(b.name) || className(classes, a.class_id).localeCompare(className(classes, b.class_id)));
  const courseCount = new Set(rows.map(row => row.external_id)).size;
  return (
    <div className="space-y-2 border-t border-gray-100 pt-3">
      <h4 className="text-sm font-semibold text-gray-900">Linked courses ({courseCount})</h4>
      <ul className="space-y-2">
        {rows.map(source => {
          const item = classes.find(entry => entry.class_id === source.class_id);
          const warning = item ? gradeWarning({ name: source.name }, item) : '';
          return (
            <li key={source.id} className={`flex flex-wrap items-center justify-between gap-2 rounded-lg p-2 text-sm ${recent.has(source.id) ? 'bg-green-50' : 'bg-gray-50'}`}>
              <div className="flex min-w-0 items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-green-700" aria-label="Linked" />
                <GoogleIcon product="classroom" size={18} />
                <div className="min-w-0">
                  <SourceName source={source} />
                  <p className="text-xs text-gray-500">Lulia class: {className(classes, source.class_id)}{source.error ? ' · Last check incomplete' : ''}</p>
                  {warning && <p className="text-xs text-amber-700">{warning}</p>}
                </div>
              </div>
              <button type="button" className={button} disabled={busy} onClick={() => onRemove(source.id)}>Remove</button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// Every active course at once, each with the Lulia classes it belongs to.
function CourseLinker({ courses, classes, sources, busy, onSave, onCancel }) {
  const [rows, setRows] = useState(() => initialRows(courses, classes, sources));
  const update = (index, change) => setRows(current => current.map((row, at) => (at === index ? change(row) : row)));
  const toggle = (index, id) => update(index, row => ({
    ...row, classIds: row.classIds.includes(id) ? row.classIds.filter(item => item !== id) : [...row.classIds, id],
  }));
  const linked = rows.filter(row => row.classIds.length).length;
  const made = newClassesFor(rows);
  const problem = rows.map(rowProblem).find(Boolean);

  if (!courses.length) {
    return (
      <div className="space-y-2 rounded-lg border border-gray-200 p-3 text-sm">
        <p>Google shows no active courses that you teach in this account.</p>
        <button type="button" className={button} onClick={onCancel}>Close</button>
      </div>
    );
  }
  return (
    <div className="space-y-3 rounded-lg border border-gray-200 p-3">
      <p className="text-sm text-gray-700">Tick the Lulia class for each course. A course can go to more than one class, and a class can hold several courses. Lulia filled in what the course names suggest.</p>
      <ul className="divide-y divide-gray-100">
        {rows.map((row, index) => {
          const making = row.classIds.includes(NEW_CLASS);
          const warnings = row.classIds
            .map(id => classes.find(item => item.class_id === id))
            .filter(Boolean)
            .map(item => gradeWarning(row.course, item))
            .filter(Boolean);
          return (
            <li key={row.course.id} className="space-y-1.5 py-2">
              <p className="text-sm font-medium text-gray-900">{courseTitle(row.course)}</p>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
                {classes.map(item => (
                  <label key={item.class_id} className="flex items-center gap-1.5">
                    <input type="checkbox" className="accent-orange-600" checked={row.classIds.includes(item.class_id)} disabled={busy} onChange={() => toggle(index, item.class_id)} />
                    {item.name}
                  </label>
                ))}
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" className="accent-orange-600" checked={making} disabled={busy} onChange={() => toggle(index, NEW_CLASS)} />
                  New class
                </label>
              </div>
              {making && (
                <div className="flex flex-wrap items-center gap-2 pl-5 text-sm">
                  <input aria-label={`Name of the new class for ${courseTitle(row.course)}`} className={field} value={row.draft.name} maxLength={200} disabled={busy}
                    onChange={(event) => update(index, current => ({ ...current, draft: { ...current.draft, name: event.target.value } }))} />
                  <select aria-label="Grade" className={field} value={row.draft.grade_level} disabled={busy}
                    onChange={(event) => update(index, current => ({ ...current, draft: { ...current.draft, grade_level: event.target.value } }))}>
                    <option value="">Grade</option>
                    {CLASS_GRADES.map(grade => <option key={grade} value={grade}>Grade {grade}</option>)}
                  </select>
                  <select aria-label="Subject" className={field} value={row.draft.subject} disabled={busy}
                    onChange={(event) => update(index, current => ({ ...current, draft: { ...current.draft, subject: event.target.value } }))}>
                    <option value="">Subject</option>
                    {CLASS_SUBJECTS.map(subject => <option key={subject} value={subject}>{subject}</option>)}
                  </select>
                </div>
              )}
              {warnings.map(warning => <p key={warning} className="pl-5 text-xs text-amber-700">{warning}</p>)}
              {rowProblem(row) && <p className="pl-5 text-xs text-red-700">{rowProblem(row)}</p>}
            </li>
          );
        })}
      </ul>
      <p className="text-sm text-gray-700">
        {linked} of {rows.length} {rows.length === 1 ? 'course' : 'courses'} will be linked.
        {made.length > 0 && ` Lulia will make ${made.length === 1 ? 'a new class' : `${made.length} new classes`}: ${made.map(item => item.name.trim()).join(', ')}.`}
        {rows.length - linked > 0 && ` Courses with nothing ticked stay unlinked.`}
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} disabled={busy || Boolean(problem)} onClick={() => onSave(rows)}>{busy ? 'Saving…' : 'Save links'}</button>
        <button type="button" className={button} disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}

export default function GoogleSettings() {
  const { teacher } = useAuth();
  const { activeClassId, classes, refreshClasses } = useClassContext();
  const lulia = useLulia();
  const [providers, setProviders] = useState(null);
  const [sources, setSources] = useState([]);
  const [courses, setCourses] = useState(null);
  const [classId, setClassId] = useState('');
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [backTo, setBackTo] = useState(null);
  const [error, setError] = useState('');
  const [recent, setRecent] = useState(() => new Set());
  const selectedClass = classes.some((item) => item.class_id === classId) ? classId : (activeClassId || '');
  const driveSources = useMemo(() => sources.filter(source => source.provider === 'drive'), [sources]);
  const courseSources = useMemo(() => sources.filter(source => source.provider === 'classroom'), [sources]);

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
    load(controller.signal).then(() => {
      // Back from Google after allowing class lists: finish the copy that was asked for.
      if (!controller.signal.aborted && takeResume((resume) => resume.action === 'copy-class-lists')) runClassListCopy();
    }).catch((cause) => {
      if (!controller.signal.aborted) setError(integrationError(cause).message);
    });
    return () => controller.abort();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function act(key, operation, { reload = true } = {}) {
    setBusy(key);
    setError('');
    setNotice('');
    try {
      const message = await operation();
      if (reload) await load();
      if (message) setNotice(message);
    } catch (cause) {
      setError(cause instanceof TeacherError ? cause.message : integrationError(cause).message);
    } finally {
      setBusy('');
    }
  }

  // Mark what this action linked, so the list shows it as just chosen.
  function markRecent(before, rows, provider) {
    const known = new Set(before.map(source => source.id));
    setRecent(new Set(rows.filter(source => source.provider === provider && !known.has(source.id)).map(source => source.id)));
  }

  // Reads one source now; false when Google could not be read or a check was already running.
  async function checkSource(source) {
    try {
      const result = await googleRequest('/sources/' + encodeURIComponent(source.id) + '/refresh', { method: 'POST' });
      return !(result.failed || result.skipped);
    } catch {
      return false;
    }
  }

  // A folder linked before Phase 72 holds only the files selected in it: it opens
  // for its files, and its check links every selected file directly inside it.
  async function selectFolderFiles(folder) {
    const ids = await pickGoogleDriveItems(folder.external_id, `Select the files in ${folder.name} for Lulia`);
    const checked = ids.length ? await checkSource(folder) : true;
    return { folder, ids, checked };
  }

  function folderReport(rows, { folder, ids, checked }) {
    if (!ids.length) return `${folder.name}: no files selected, so Lulia can't read it yet. Use "Select files in this folder" when you're ready.`;
    const linked = new Set(rows.filter(row => row.drive_folder_id === folder.id).map(row => row.external_id));
    const found = ids.filter(id => linked.has(id)).length;
    const parts = [`${folder.name}: ${found} ${found === 1 ? 'file' : 'files'} linked.`];
    if (!checked) parts.push('Some could not be read yet. Use Refresh now to try again.');
    else if (found < ids.length) parts.push(`${ids.length - found} of the selected files are not directly inside it.`);
    return parts.join(' ');
  }

  function chooseDriveSource(folder) {
    return act('drive', async () => {
      const before = sources;
      if (folder) {
        const picked = await selectFolderFiles(folder);
        if (!picked.ids.length) return;
        const rows = await load();
        markRecent(before, rows, 'drive');
        return folderReport(rows, picked);
      }
      const ids = await pickGoogleDriveItems();
      if (!ids.length) return;
      const chosen = [];
      const refused = [];
      for (const id of ids) {
        try {
          chosen.push((await googleJson('/drive/sources', 'PUT', { class_id: selectedClass, external_id: id })).source);
        } catch (cause) {
          refused.push(integrationError(cause).message);
        }
      }
      let unchecked = 0;
      for (const source of chosen) {
        if (!(await checkSource(source))) unchecked += 1;
      }
      const rows = await load();
      markRecent(before, rows, 'drive');
      const parts = [];
      if (chosen.length) parts.push(`Chosen for ${className(classes, selectedClass)}: ${chosen.map(source => source.name).join(', ')}.`);
      if (unchecked) parts.push(`${unchecked} could not be read yet. Use Refresh now to try again.`);
      if (refused.length) parts.push(`${refused.length} could not be chosen: ${refused[0]}`);
      return parts.join(' ');
    }, { reload: false });
  }

  function runClassListCopy() {
    return act('classroom', async () => {
      const summary = classListSummary((await copyClassLists()).classes);
      lulia?.refresh?.();
      return summary;
    });
  }

  // Class lists need one more Google permission, asked for only here.
  function copyLists() {
    if (!providers?.classroom?.can_read_rosters) {
      return act('classroom', () => connectAndReturn('classroom', { roster: true, resume: { action: 'copy-class-lists' } }), { reload: false });
    }
    return runClassListCopy();
  }

  function openCourses() {
    return act('classroom', async () => {
      const result = await googleRequest('/classroom/courses');
      setCourses(result.courses || []);
    }, { reload: false });
  }

  function saveCourseLinks(rows) {
    return act('classroom', async () => {
      const before = sources;
      const made = newClassesFor(rows);
      const createdIds = new Map();
      const createdNames = [];
      try {
        for (const item of made) {
          let created;
          try {
            created = await apiFetch('/api/v1/classes/', {
              method: 'POST',
              body: JSON.stringify({
                teacher_id: teacher?.teacher_id, name: item.name.trim(), grade_level: item.grade_level,
                subject: item.subject, school_year: schoolYear(),
              }),
            });
          } catch {
            throw new TeacherError(`Lulia could not make the class ${item.name.trim()}.${createdNames.length ? ` It made ${createdNames.join(', ')} first. Open the course list again to finish.` : ''}`);
          }
          if (!created?.class_id) throw new TeacherError(`Lulia could not make the class ${item.name.trim()}.`);
          for (const courseId of item.courseIds) createdIds.set(courseId, created.class_id);
          createdNames.push(item.name.trim());
        }
        await googleJson('/classroom/links', 'PUT', linksBody(rows, createdIds));
        setCourses(null);
        const rowsAfter = await load();
        markRecent(before, rowsAfter, 'classroom');
        lulia?.refresh?.();
        const linkedNow = rows.filter(row => row.classIds.length).length;
        return `Saved: ${linkedNow} of ${rows.length} ${rows.length === 1 ? 'course' : 'courses'} linked.`
          + (createdNames.length ? ` New ${createdNames.length === 1 ? 'class' : 'classes'}: ${createdNames.join(', ')}.` : '');
      } finally {
        if (createdNames.length) {
          await refreshClasses?.();
          // The table was built before the new classes existed: reopening it matches them by name.
          setCourses(null);
        }
      }
    }, { reload: false });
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

  function removeSource(provider, sourceId) {
    return act(provider, async () => {
      await googleRequest('/sources/' + encodeURIComponent(sourceId), { method: 'DELETE' });
      return provider === 'classroom' ? 'Course link removed.' : 'Removed from Lulia. Nothing changed in your Drive.';
    });
  }

  // Google is switched off on this server: there is nothing to show or connect.
  const offered = providers && Object.values(providers).some((service) => service.enabled);
  if (providers && !offered && !notice) return null;

  return (
    <section className="mb-6 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="integrations-heading">
      <h2 id="integrations-heading" className="font-serif text-xl text-gray-900">Google</h2>
      <p className="mt-1 text-sm text-gray-500">Google asks for Drive and Classroom permissions separately. Manage your connected accounts here.</p>
      {providers?.classroom?.enabled && providers?.drive?.enabled && (
        <div className="mt-3 rounded-xl bg-[var(--warm-card)] p-3 text-sm text-[var(--text-mid)]">
          <h3 className="font-semibold text-[var(--text-dark)]">Automatic Slides checks</h3>
          <p className="mt-1">Once you agree, Lulia checks graded Slides assignments hourly across all linked classes while connected. This includes older assignments.
            It checks Classroom turn-ins and reads answer boxes in copies you choose in Google Drive, even before students turn them in.
            Checks use no AI and never grade work. Daily sync settings below are separate.</p>
          <Link href="/grades/classroom" className="mt-1 inline-block font-semibold underline">Review Slides checks and quiz alerts</Link>
        </div>
      )}
      {notice && <p role="status" className="mt-3 text-sm text-gray-700">{notice}</p>}
      {backTo && <a href={backTo.path} className="mt-2 inline-block text-sm font-semibold underline">{backTo.label}</a>}
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      {!providers && !error && <p className="mt-3 text-sm text-gray-500">Checking Google connections…</p>}
      {providers && offered && (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {services.map(({ id, name, description }) => {
            const state = providers[id];
            if (!state || !state.enabled) return null;
            const reconnect = ['reconnect', 'reconnect_required', 'expired', 'revoked'].includes(state.status);
            const stored = state.connected || reconnect;
            const usable = !busy && !reconnect && state.enabled;
            return (
              <article key={id} className="space-y-3 rounded-xl border border-gray-200 p-4">
                <div className="flex items-center gap-3">
                  <GoogleIcon product={id} size={32} />
                  <h3 className="font-semibold text-gray-900">{name}</h3>
                </div>
                <p className="text-sm text-gray-600">{description}</p>
                {stored && <p className="text-sm font-medium text-gray-800">{state.email}</p>}
                {stored && <p className="text-xs text-gray-500">Last successful check {state.last_success_at ? new Date(state.last_success_at).toLocaleString() : 'is pending.'}{state.status === 'stale' ? ' Showing the last available results.' : ''}</p>}
                {!stored && <p className="text-sm text-gray-500">{id === 'classroom' ? 'Allow access to your courses and classwork, then link your courses.' : 'Not connected.'}</p>}
                {(!state.connected || reconnect) && (
                  <button className={reconnect ? primary : button} type="button" disabled={Boolean(busy)} onClick={() => act(id, () => startGoogleConnection(id), { reload: false })}>
                    <GoogleIcon product={id} size={18} onColor={reconnect} />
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
                      <button className={button} type="button" disabled={!usable} onClick={() => refresh(id)}><RefreshCw aria-hidden className="h-4 w-4" />Refresh now</button>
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
                        <label className="block text-sm font-semibold text-gray-700">
                          Choose for class
                          <select className="ml-2 rounded-lg border border-gray-200 p-2 text-sm font-normal" value={selectedClass} onChange={(event) => setClassId(event.target.value)} disabled={Boolean(busy)}>
                            <option value="">Choose a class</option>
                            {classes.map((item) => <option key={item.class_id} value={item.class_id}>{item.name}</option>)}
                          </select>
                        </label>
                        <div className="flex flex-wrap gap-2">
                          <button className={button} type="button" disabled={!usable || !selectedClass} onClick={() => chooseDriveSource()}>
                            <GoogleIcon product="drive" size={18} /> Choose from Google Drive
                          </button>
                        </div>
                        <p className="text-xs text-gray-600">Open any folder, or a shared drive on its own tab, and select as many files as you like: click each one, or click the first and Shift+click the last.</p>
                        <p className="text-xs text-gray-600">Lulia reads only the files you select, so the rest of your Drive stays private.</p>
                        <p className="text-xs text-gray-600">Lulia can read Google Docs, Word files (.docx), the first tab of a Google Sheet or an Excel file (.xlsx), CSVs, and PDFs with selectable text.</p>
                      </div>
                    )}
                    {id === 'drive' && (
                      <DriveSources sources={driveSources} classes={classes} recent={recent} busy={Boolean(busy)} canChoose={state.connected && !reconnect}
                        onChooseFiles={folder => chooseDriveSource(folder)} onRemove={(sourceId) => removeSource('drive', sourceId)} />
                    )}
                    {id === 'classroom' && !courses && (
                      <div className="flex flex-wrap gap-2">
                        <button className={courseSources.length ? button : primary} type="button" disabled={!usable} onClick={openCourses}>
                          <GoogleIcon product="classroom" size={18} onColor={!courseSources.length} />
                          {courseSources.length ? 'Change linked courses' : 'Link your courses'}
                        </button>
                        {courseSources.length > 0 && (
                          <button className={button} type="button" disabled={!usable} onClick={copyLists}>
                            <GoogleIcon product="classroom" size={18} /> Copy class lists
                          </button>
                        )}
                      </div>
                    )}
                    {id === 'classroom' && !courses && courseSources.length > 0 && (
                      <p className="text-xs text-gray-600">
                        Copy class lists adds each linked course&apos;s students to its Lulia class, so scanned papers sort by student. Names already there keep their numbers, and names never go to an AI model.
                        {!state.can_read_rosters && ' Google asks you once to allow Lulia to see your class lists.'}
                      </p>
                    )}
                    {id === 'classroom' && courses && (
                      <CourseLinker courses={courses} classes={classes} sources={courseSources} busy={Boolean(busy)}
                        onSave={saveCourseLinks} onCancel={() => setCourses(null)} />
                    )}
                    {id === 'classroom' && (
                      <LinkedCourses sources={courseSources} classes={classes} recent={recent} busy={Boolean(busy)}
                        onRemove={(sourceId) => removeSource('classroom', sourceId)} />
                    )}
                  </>
                )}
              </article>
            );
          })}
          <p className="text-xs text-gray-400 lg:col-span-2">Google Drive and Google Classroom are trademarks of Google LLC.</p>
        </div>
      )}
    </section>
  );
}
