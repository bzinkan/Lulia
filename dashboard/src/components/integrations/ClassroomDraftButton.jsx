'use client';

import GoogleIcon from '@/components/GoogleIcon';
import { useCallback, useEffect, useRef, useState } from 'react';
import { connectAndReturn, googleJson, googleRequest, takeResume } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, classroomWorkId, defaultClassroomCourse, integrationError } from '@/lib/integrationHandoff.mjs';

const button = 'inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm font-semibold text-stone-800 disabled:opacity-50';
const input = 'mt-1 w-full rounded-lg border border-stone-300 bg-white p-2 text-sm font-normal';

export function useClassroomDraftAvailability() {
  const [state, setState] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    googleRequest('', { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) setState(result.providers?.classroom ?? null);
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);
  return state;
}

export default function ClassroomDraftButton({
  assignmentId, title, classroom, publication, returnPath, preferredClassId, label, className = button, style, disabled = false,
}) {
  const [open, setOpen] = useState(Boolean(publication && classroom?.connected));
  const [connecting, setConnecting] = useState(false);

  // Back from Google's permission page: open the draft window that asked for it.
  useEffect(() => {
    if (!assignmentId || !classroom?.connected) return;
    if (takeResume((r) => r?.type === 'classroom_draft' && r.assignment_id === assignmentId)) setOpen(true);
  }, [assignmentId, classroom?.connected]);

  if (!assignmentId || !classroom?.enabled) return null;
  if (!classroom.connected) {
    return (
      <button type="button" className={className} style={style} disabled={disabled || connecting} onClick={() => {
        setConnecting(true);
        connectAndReturn('classroom', { returnPath, resume: { type: 'classroom_draft', assignment_id: assignmentId } })
          .catch(() => setConnecting(false));
      }}>
        <GoogleIcon product="classroom" size={18} /> {connecting ? 'Opening Google…' : (label || 'Send to Classroom')}
      </button>
    );
  }

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={className} style={style} disabled={disabled}>
        <GoogleIcon product="classroom" size={18} /> {label || 'Send to Classroom as draft'}
      </button>
      {open && <DraftReview key={assignmentId} assignmentId={assignmentId} initialTitle={title}
        preferredClassId={preferredClassId} classroom={classroom} publication={publication} returnPath={returnPath} onClose={() => setOpen(false)} />}
    </>
  );
}

/** Links one of the teacher's active Classroom courses to the Lulia class; null while they load. */
export function LinkCourse({ courses, busy, onLink }) {
  const [pick, setPick] = useState('');
  return (
    <div className="space-y-2 rounded-xl border border-stone-200 bg-stone-50 p-3 text-sm">
      <p>Link a Classroom course to this Lulia class.</p>
      <div className="flex flex-wrap gap-2">
        <select aria-label="Classroom course for this class" className="rounded-lg border border-stone-300 bg-white p-2 text-sm"
          value={pick} onChange={(event) => setPick(event.target.value)} disabled={busy || !courses}>
          <option value="">{!courses ? 'Loading your courses…' : courses.length ? 'Choose a course' : 'No active courses'}</option>
          {(courses || []).map((item) => <option key={item.id} value={item.id}>{item.name}{item.section ? ` — ${item.section}` : ''}</option>)}
        </select>
        <button type="button" className={button} disabled={busy || !pick} onClick={() => onLink(pick)}>Use this course</button>
      </div>
    </div>
  );
}

/** One material's draft. `initialCourse` and `uncertain` open it on a draft Google never confirmed. */
export function DraftReview({ assignmentId, initialTitle, classroom, publication, returnPath, preferredClassId, initialCourse = null, uncertain = false, onClose }) {
  const dialog = useRef(null);
  const [courses, setCourses] = useState([]);
  const [attachments, setAttachments] = useState([]);
  const [version, setVersion] = useState(null);
  const [selectedCourse, setCourse] = useState(initialCourse);
  const [attachment, setAttachment] = useState('');
  const [title, setTitle] = useState((initialTitle || 'Material').slice(0, 200));
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [preview, setPreview] = useState(null);
  const [due, setDue] = useState(publication?.dueDate ? publication.dueDate + 'T' + (publication.dueTime || '23:59') : '');
  const [loadPreview, setLoadPreview] = useState(0);
  const [needsRecovery, setNeedsRecovery] = useState(uncertain);
  const [checkedCourse, setCheckedCourse] = useState(false);
  const [foundLink, setFoundLink] = useState('');
  const [notice, setNotice] = useState('');
  const [classId, setClassId] = useState(null);
  const [activeCourses, setActiveCourses] = useState(null);
  const prepared = useRef(false);
  const path = '/classroom/drafts/' + encodeURIComponent(assignmentId);
  const reviewPath = preferredClassId ? `${path}?class_id=${encodeURIComponent(preferredClassId)}` : path;
  const wantsPublication = Boolean(publication);
  const requestedCourse = publication?.requestedCourse || '';
  const requireChoice = Boolean(publication?.requireCourseChoice || requestedCourse);
  const defaultCourse = defaultClassroomCourse(courses, activeCourses, requestedCourse, requireChoice);
  const course = selectedCourse ?? defaultCourse;
  const linkedChoices = requireChoice ? (activeCourses || []).filter(c => courses.some(link => link.id === c.id)) : courses;
  const offerLink = !courses.length || (requireChoice && !defaultCourse);
  useEffect(() => {
    if (!result || !wantsPublication || !classId || !course || !version) return;
    let live = true;
    googleJson(path + '/preview', 'POST', {class_id:classId, course_id:course, version})
      .then(next => { if (live) { setPreview(next); setError(null); } })
      .catch(cause => { if (live) { setPreview(null); setError(integrationError(cause)); } });
    return () => { live = false; };
  }, [result,wantsPublication,classId,course,version,path,loadPreview]);

  async function publish() {
    if (!preview || !publication || busy) return;
    setBusy(true); setError(null);
    try {
      const receipt = await googleJson(path + '/publish','POST',{class_id:classId,course_id:course,version,
        preview_id:preview.preview_id,confirmed:true});
      if (receipt.status !== 'published' || !allowedGoogleUrl(receipt.url)) throw new Error('Missing publication receipt');
      await publication.onPublished(receipt.url);
      onClose();
    } catch (cause) {
      setPreview(null); setError(integrationError(cause));
    } finally { setBusy(false); }
  }

  function applyMaterial(material) {
    const available = material.attachments ?? [];
    const usable = available.find((item) => !item.disabled);
    setCourses(material.courses ?? []);
    setVersion(material.version);
    setAttachments(available);
    setAttachment(usable?.type ?? '');
    setClassId(material.class_id ?? null);
  }

  // Verify named destinations against current Google course names and sections.
  useEffect(() => {
    if (loading || (courses.length && !requireChoice) || !classId || activeCourses) return;
    const controller = new AbortController();
    googleRequest('/classroom/courses', {signal:controller.signal})
      .then((result) => { if (!controller.signal.aborted) setActiveCourses(result.courses || []); })
      .catch((cause) => { if (!controller.signal.aborted) setError(integrationError(cause)); });
    return () => controller.abort();
  }, [loading, courses.length, classId, activeCourses, requireChoice]);

  async function linkCourse(pick) {
    if (!pick || !classId || busy) return;
    setBusy(true);
    setError(null);
    try {
      await googleJson('/classroom/sources', 'PUT', { class_id: classId, external_id: pick });
      applyMaterial(await googleRequest(reviewPath));
      setCourse(pick);
    } catch (cause) {
      setError(integrationError(cause));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    dialog.current.showModal();
    const controller = new AbortController();
    const options = { signal: controller.signal };
    googleRequest(reviewPath, options)
      .then((material) => {
        if (controller.signal.aborted) return;
        applyMaterial(material);
      })
      .catch((cause) => {
        if (!controller.signal.aborted) setError(integrationError(cause));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [reviewPath]);

  const createDraft = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setNotice('');
      setResult(await googleJson(path, 'POST', { course_id: course, title: title.trim(), attachment, version,
        ...(wantsPublication && due ? {due_at:new Date(due).toISOString()} : {}) }));
    } catch (cause) {
      const detail = integrationError(cause);
      setError(detail);
      if (detail.code === 'draft_uncertain') setNeedsRecovery(true);
    } finally {
      setBusy(false);
    }
  }, [path,course,title,attachment,version,wantsPublication,due]);

  useEffect(() => {
    if (prepared.current || loading || !wantsPublication || !classroom.can_write || !title.trim() ||
        selectedCourse !== null || !defaultCourse || course !== defaultCourse || attachments.filter(item => !item.disabled).length !== 1 ||
        !attachment || !version) return;
    prepared.current = true;
    void createDraft();
  }, [loading,wantsPublication,classroom.can_write,title,selectedCourse,defaultCourse,course,attachments,attachment,version,createDraft]);

  function send(event) {
    event.preventDefault();
    if (!busy && !result) void createDraft();
  }

  async function reconcile(resolution) {
    const courseworkId = classroomWorkId(foundLink);
    if (busy || !checkedCourse || (resolution === 'found' && !courseworkId)) return;
    setBusy(true);
    setError(null);
    try {
      const response = await googleJson(path + '/reconcile', 'POST', {
        course_id: course,
        version,
        resolution,
        checked_classroom: true,
        ...(resolution === 'found' && { coursework_id: courseworkId }),
      });
      if (response.status === 'retry_allowed') {
        setNeedsRecovery(false);
        setCheckedCourse(false);
        setNotice('You can now try creating the draft again.');
      } else {
        setResult(response);
      }
    } catch (cause) {
      setError(integrationError(cause));
    } finally {
      setBusy(false);
    }
  }

  async function consent() {
    setBusy(true);
    setError(null);
    try {
      await connectAndReturn('classroom', { write: true, returnPath, resume: { type: 'classroom_draft', assignment_id: assignmentId } });
    } catch (cause) {
      setError(integrationError(cause));
      setBusy(false);
    }
  }

  const selectedAttachment = attachments.find((item) => item.type === attachment);
  const courseUrl = allowedGoogleUrl(courses.find((item) => item.id === course)?.url);
  const resultUrl = allowedGoogleUrl(result?.url) || courseUrl;

  return (
    <dialog ref={dialog} aria-label="Review Classroom draft" onClose={onClose}
      className="w-[min(92vw,34rem)] rounded-2xl border border-stone-200 bg-white p-6 text-stone-800 shadow-xl backdrop:bg-stone-950/50">
      <form onSubmit={send} className="space-y-4">
        <h2 className="flex items-center gap-2 font-serif text-xl"><GoogleIcon product="classroom" size={28} /> Review Classroom draft</h2>
        {loading && <p role="status" className="text-sm">Loading Classroom courses and the student copy…</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error.message}</p>}
        {notice && <p role="status" className="text-sm">{notice}</p>}
        {result && publication ? (
          <section className="space-y-2 text-sm" aria-label="Classroom publication preview">
            {preview ? <>
              <h3 className="font-bold">{preview.title}</h3>
              <p>{preview.recipients}</p>
              <p>{preview.due_at ? 'Due ' + new Date(preview.due_at).toLocaleString() : 'No due date'}</p>
              {preview.max_points != null && <p>{preview.max_points} points</p>}
              <p className="whitespace-pre-wrap">{preview.description}</p>
              {preview.materials.map((item,index) => <p className="break-all" key={index}>{item.title} · {item.url}</p>)}
              {preview.status !== 'published' && resultUrl && <a className="flex items-center gap-1.5 underline" href={resultUrl} target="_blank" rel="noreferrer"><GoogleIcon product="classroom" size={16} /> Edit private draft in Classroom</a>}
              {preview.status !== 'published' && <button type="button" className={button} onClick={() => {setPreview(null);setLoadPreview(n => n + 1);}}>Refresh preview</button>}
              {preview.status === 'published' ? <button className={button} type="button" onClick={() => publication.onPublished(preview.url)}>Use verified published assignment</button>
                : <button type="button" disabled={busy} className={button} onClick={publish}><GoogleIcon product="classroom" size={18} /> {busy ? 'Checking publication…' : 'Confirm and publish to this course'}</button>}
            </> : <button type="button" className={button} onClick={() => setLoadPreview(n => n + 1)}><GoogleIcon product="classroom" size={18} /> Check current Classroom preview</button>}
          </section>
        ) : result ? (
          <p role="status" className="text-sm">Classroom draft ready. {resultUrl && <a className="inline-flex items-center gap-1.5 font-semibold underline" href={resultUrl} target="_blank" rel="noreferrer"><GoogleIcon product="classroom" size={16} /> Open in Classroom</a>}</p>
        ) : (
          <>
            {requestedCourse && <p className="text-sm">Requested Classroom course: <strong>{requestedCourse}</strong></p>}
            {requireChoice && !defaultCourse && <p className="text-sm">Choose the destination course before creating this draft.</p>}
            <label className="block text-sm font-semibold">
              Destination course
              <select className={input} value={course} onChange={(event) => setCourse(event.target.value)} disabled={busy || loading || needsRecovery} required>
                <option value="">{linkedChoices.length ? 'Choose a course' : 'No linked course selected'}</option>
                {linkedChoices.map((item) => <option key={item.id} value={item.id}>{item.name}{item.section ? ` — ${item.section}` : ''}</option>)}
              </select>
            </label>
            <label className="block text-sm font-semibold">
              Title
              <input className={input} value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} disabled={busy || needsRecovery} required />
            </label>
            <label className="block text-sm font-semibold">
              Attachment
              <select className={input} value={attachment} onChange={(event) => setAttachment(event.target.value)} disabled={busy || loading || needsRecovery} required>
                <option value="">{attachments.length ? 'Choose an attachment' : 'No student-ready attachment'}</option>
                {attachments.map((item) => <option key={item.type} value={item.type} disabled={item.disabled}>{item.label}</option>)}
              </select>
            </label>
            {!loading && offerLink && (classId ? (
              <LinkCourse courses={activeCourses} busy={busy} onLink={linkCourse} />
            ) : (
              <p className="text-sm">This material is not in a class yet. Print it for a class first, then send it to that class&apos;s Classroom course.</p>
            ))}
            {selectedAttachment?.type === 'link' && selectedAttachment.url && <p className="break-all text-xs text-stone-600">{selectedAttachment.url}</p>}
            {selectedAttachment?.type === 'pdf' && <p className="text-sm">The student PDF is uploaded privately and attached for student viewing.</p>}
            {selectedAttachment?.type === 'student_text' && <p className="text-sm">The student questions will appear in the assignment instructions.</p>}
            {publication && <label className="block text-sm font-semibold">Due date and time (optional)
              <input type="datetime-local" className={input} value={due} onChange={e => setDue(e.target.value)} disabled={busy || needsRecovery} /></label>}
            {!classroom.can_write && !loading && <p className="text-sm">Classroom asks for assignment access before Lulia can create your first draft.</p>}
          </>
        )}
        {needsRecovery && !result && (
          <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm">
            <p>Check the course’s Classwork for this draft before sending it again. {courseUrl && <a href={courseUrl} className="inline-flex items-center gap-1.5 font-semibold underline" target="_blank" rel="noreferrer"><GoogleIcon product="classroom" size={16} /> Open Classroom</a>}</p>
            <label className="flex gap-2"><input type="checkbox" checked={checkedCourse} onChange={(event) => setCheckedCourse(event.target.checked)} /> I checked Classroom for this draft</label>
            <label className="block">
              Draft link or coursework ID if found
              <input className={input} value={foundLink} onChange={(event) => setFoundLink(event.target.value)} />
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" className={button} disabled={busy || !checkedCourse || !classroomWorkId(foundLink)} onClick={() => reconcile('found')}>Link existing draft</button>
              <button type="button" className={button} disabled={busy || !checkedCourse || Boolean(foundLink.trim())} onClick={() => reconcile('not_found')}>I found no draft</button>
            </div>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <button type="button" className={button} onClick={onClose}>{result ? 'Done' : 'Close'}</button>
          {!result && !needsRecovery && (
            error?.code === 'classroom_write_required' || !classroom.can_write ? (
              <button type="button" className={button} disabled={busy || loading || !course || !attachment || !title.trim()} onClick={consent}><GoogleIcon product="classroom" size={18} /> Allow Classroom drafts</button>
            ) : (
              <button type="submit" className={button} disabled={busy || loading || !course || !attachment || !title.trim() || error?.code === 'draft_uncertain'}><GoogleIcon product="classroom" size={18} /> {busy ? 'Creating draft…' : 'Create draft'}</button>
            )
          )}
        </div>
      </form>
    </dialog>
  );
}
