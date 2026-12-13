'use client';

import ExportIcon from '@/components/exports/ExportIcon';
import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import UseInClass from '@/components/UseInClass';
import { ArrowLeft, FileDown, Loader2, Presentation, Printer, RefreshCw } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import BoardView from '@/components/BoardView';
import GoogleButtons from '@/components/exports/GoogleButtons';
import { errorText } from '@/components/exports/ExportMenu';
import ChangeBox from '@/components/next-week/ChangeBox';

const STAGES = { writing: 'Writing the guide', checking: 'Checking every answer', rendering: 'Drawing the pictures' };

/**
 * A teacher guide (Phase 119): the page to print, its pictures for the board, and a box to say what to change.
 * It is the teacher's: no student copy, no scan code, no Classroom, no questions.
 */
export default function GuideView({ assignment, back, onReload }) {
  const router = useRouter();
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [board, setBoard] = useState(false);
  const [chat, setChat] = useState([]);
  const onPage = useRef(true);
  useEffect(() => { onPage.current = true; return () => { onPage.current = false; }; }, []);
  const id = assignment.assignment_id;
  const making = assignment.status === 'generating';
  const failed = assignment.status === 'failed';
  const guide = assignment.content_json?.guide;
  const lesson = guide?.lesson || assignment.work_order?.lesson || {};

  // Each part takes up to a minute, so the page asks how far along it is.
  useEffect(() => {
    if (!making) return undefined;
    const timer = setInterval(onReload, 3000);
    return () => clearInterval(timer);
  }, [making, onReload]);

  async function open(kind) {
    setBusy(kind); setNotice('');
    try {
      const path = kind === 'pptx' ? 'pptx?variant=teacher&download=1' : `pdf?variant=teacher${kind === 'download' ? '&download=1' : ''}`;
      const r = await apiFetch(`/api/v1/assignments/${id}/${path}`);
      const url = r?.pdf_url || r?.pptx_url;
      if (!url) throw new Error('not ready');
      if (kind === 'print') window.open(url, '_blank', 'noopener');
      else {
        const link = document.createElement('a');
        link.href = url;
        link.rel = 'noopener';
        document.body.appendChild(link);
        link.click();
        link.remove();
      }
    } catch (e) {
      setNotice(errorText(e, 'That file could not be made. Try again.'));
    } finally {
      setBusy('');
    }
  }

  // Both make a new version and keep this one; the job runner writes it, so the new page shows its progress.
  async function again(notes = '') {
    setBusy(notes ? 'change' : 'again'); setNotice('');
    try {
      const r = await apiFetch(`/api/v1/assignments/${id}/revise`, {
        method: 'POST', body: JSON.stringify({ action: 'regenerate', notes: notes || null }),
      });
      // Not when the teacher went to another class or page meanwhile.
      if (onPage.current) router.push(`/assignments/${r.assignment_id}${back.search}`);
      return true;
    } catch (e) {
      const said = errorText(e, 'Lulia could not start that. Try again.');
      if (!notes) setNotice(said);
      else setChat([{ role: 'teacher', text: notes }, { role: 'lulia', text: said }]);
      return false;
    } finally {
      setBusy('');
    }
  }

  const btn = 'bg-white hover:bg-gray-50 text-gray-700 border border-gray-300 px-3 py-2 rounded-lg font-medium text-sm transition-colors flex items-center gap-2 disabled:opacity-50';
  const day = lesson.learning_objectives?.length ? {
    title: lesson.title, date: lesson.date, learning_objectives: lesson.learning_objectives,
    procedures: (lesson.procedures || []).map(p => ({ phase: p.phase, duration_minutes: p.minutes })),
  } : null;
  return (
    <div>
      {board && <BoardView guideId={id} day={day} onClose={() => setBoard(false)} />}
      <Link href={back.href} className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 mb-4">
        <ArrowLeft className="w-4 h-4" /> {back.label}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">{making ? `Teacher guide: ${lesson.title || ''}` : assignment.title}</h1>
          <p className="mt-2 text-sm text-gray-500">
            {[lesson.phase, lesson.minutes ? `${lesson.minutes} minutes` : '', new Date(assignment.created_at).toLocaleDateString()].filter(Boolean).join(' · ')}
          </p>
          <p className="text-sm text-gray-600 mt-1">For you. Students don’t get this, and nothing in it is graded.</p>
        </div>
        {!making && !failed && (
          <div className="flex flex-wrap gap-2">
            <UseInClass material={assignment} />
            <button type="button" onClick={() => setBoard(true)} className="action-primary px-3 py-2 rounded-lg font-medium text-sm flex items-center gap-2">
              <Presentation className="w-4 h-4" /> Present
            </button>
            <button type="button" disabled={!!busy} onClick={() => open('print')} className={btn}>
              {busy === 'print' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Printer className="w-4 h-4" />} Print
            </button>
            <button type="button" disabled={!!busy} onClick={() => open('download')} className={btn}>
              {busy === 'download' ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileDown className="w-4 h-4" />} PDF
            </button>
            <button type="button" disabled={!!busy} onClick={() => open('pptx')} className={btn}>
              {busy === 'pptx' ? <Loader2 className="w-4 h-4 animate-spin" /> : <ExportIcon product="pptx" />} Board pictures (PowerPoint)
            </button>
            <button type="button" disabled={!!busy} onClick={() => again()} className={btn}>
              {busy === 'again' ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />} Make a different one
            </button>
          </div>
        )}
      </div>

      {notice && <div role="alert" className="mb-4 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">{notice}</div>}
      {!making && !failed && (
        <>
          <GoogleButtons assignmentId={id} templateId="teacher_guide" label="Board pictures" className="mb-4" disabled={!!busy} />
          {guide && guide.checked === false && (
            <div className="mb-4 text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
              Lulia’s second check didn’t run on this guide, so look over its answers before you teach.
            </div>
          )}
        </>
      )}

      <div className="mb-4 bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
        {making ? (
          <div className="p-10 text-center text-gray-500 text-sm flex items-center justify-center gap-2" role="status">
            <Loader2 className="w-4 h-4 animate-spin" /> {STAGES[assignment.stage] || 'Starting'}… A guide takes two or three minutes.
          </div>
        ) : failed ? (
          <div className="p-10 text-center text-sm">
            <p className="text-red-600">{assignment.error || 'This guide could not be made.'}</p>
            {assignment.source_assignment_id && (
              <Link href={`/assignments/${assignment.source_assignment_id}${back.search}`} className="inline-block mt-3 text-indigo-600 hover:text-indigo-700">
                Back to the guide you had
              </Link>
            )}
          </div>
        ) : (
          <iframe title={assignment.title} sandbox="" srcDoc={assignment.answer_key_html || ''} className="w-full" style={{ height: 1180, border: 0 }} />
        )}
      </div>

      {!making && !failed && (
        <div className="mb-6 bg-white rounded-xl border border-gray-200 shadow-sm px-4 pb-4">
          <ChangeBox id="guide-change" title="Tell Lulia what to change in this guide" chat={chat} busy={busy === 'change'} disabled={!!busy}
            busyText="Starting…" onSend={again}
            placeholder={'Try "make it shorter" or "use apples instead of plants"'}
            hint="You get a new version in two or three minutes; this one is kept. What you don’t mention stays word for word." />
        </div>
      )}
    </div>
  );
}
