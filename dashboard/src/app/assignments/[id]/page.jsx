'use client';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import {
  ArrowLeft, Download, BookOpen, CheckCircle, AlertCircle, Printer, KeyRound, FileDown, Loader2,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';

/**
 * Assignment detail (Phase 0 of docs/CHAT_FIRST_PLAN.md): previews the stored
 * HTML (student view or with the answer key), prints and downloads real PDFs via
 * GET /assignments/{id}/pdf, and keeps the question table for a quick scan.
 */
export default function AssignmentDetail() {
  const params = useParams();
  const [assignment, setAssignment] = useState(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState('student');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    async function load() {
      try {
        const data = await apiFetch(`/api/v1/assignments/${params.id}`);
        setAssignment(data);
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    }
    if (params.id) load();
  }, [params.id]);

  function downloadHtml(html, filename) {
    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  // The PDF endpoint renders on first request (Playwright, server side) and
  // caches by version, so the second click is instant.
  async function openPdf(variant, { download = false } = {}) {
    const action = `${variant}${download ? '-download' : ''}`;
    setBusy(action); setNotice(null);
    try {
      const qs = `variant=${variant}${download ? '&download=1' : ''}`;
      const r = await apiFetch(`/api/v1/assignments/${params.id}/pdf?${qs}`);
      if (r?.pdf_url) window.open(r.pdf_url, '_blank', 'noopener');
      else setNotice('The PDF is not available for this assignment yet.');
    } catch (e) {
      setNotice(e.message);
    } finally {
      setBusy(null);
    }
  }

  if (loading) {
    return (
      <div className="animate-pulse space-y-4">
        <div className="h-8 bg-gray-200 rounded w-1/3"></div>
        <div className="h-4 bg-gray-200 rounded w-1/2"></div>
        <div className="h-96 bg-gray-200 rounded-xl"></div>
      </div>
    );
  }

  if (error || !assignment) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
        <AlertCircle className="w-8 h-8 text-red-400 mx-auto mb-2" />
        <p className="text-red-700">{error || 'Assignment not found'}</p>
        <Link href="/calendar" className="text-indigo-600 hover:text-indigo-700 text-sm mt-2 inline-block">
          Back to Calendar
        </Link>
      </div>
    );
  }

  const questions = assignment.questions || [];
  const qaReport = assignment.qa_report || {};
  const studentHtml = assignment.student_html || '';
  const keyHtml = assignment.answer_key_html || '';
  const html = tab === 'teacher' ? keyHtml : studentHtml;
  const generating = assignment.status === 'generating';
  const failed = assignment.status === 'failed';
  const topic = assignment.work_order?.topic;
  const safeTitle = (assignment.title || 'assignment').replace(/[\\/:*?"<>|]+/g, ' ').trim();

  const btn = 'bg-white hover:bg-gray-50 text-gray-700 border border-gray-300 px-3 py-2 rounded-lg font-medium text-sm transition-colors flex items-center gap-2 disabled:opacity-50';
  const toggle = (active) => `px-3 py-1.5 text-sm font-medium flex items-center gap-1 ${active ? 'bg-indigo-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`;

  return (
    <div>
      <Link href="/calendar" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 mb-4">
        <ArrowLeft className="w-4 h-4" />
        Back to Calendar
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">{assignment.title}</h1>
          <div className="flex flex-wrap items-center gap-3 mt-2 text-sm text-gray-500">
            <span className="capitalize">{assignment.output_template_id?.replace(/_/g, ' ')}</span>
            <span>·</span>
            <span>{questions.length} questions</span>
            <span>·</span>
            <span>{new Date(assignment.created_at).toLocaleDateString()}</span>
            {assignment.version > 1 && (<><span>·</span><span>v{assignment.version}</span></>)}
          </div>
          {topic && <p className="text-sm text-gray-600 mt-1">Topic: {topic}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="flex rounded-lg overflow-hidden border border-gray-300">
            <button type="button" onClick={() => setTab('student')} className={toggle(tab === 'student')}>Student view</button>
            <button type="button" onClick={() => setTab('teacher')} className={toggle(tab === 'teacher')}>
              <KeyRound className="w-3.5 h-3.5" /> With key
            </button>
          </div>
          <button type="button" disabled={!studentHtml || !!busy} onClick={() => openPdf('student')} className={btn}>
            {busy === 'student' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Printer className="w-4 h-4" />}
            Print
          </button>
          <button type="button" disabled={!keyHtml || !!busy} onClick={() => openPdf('teacher', { download: true })} className={btn}>
            {busy === 'teacher-download' ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileDown className="w-4 h-4" />}
            PDF with key
          </button>
          <button type="button" disabled={!studentHtml || !!busy} onClick={() => openPdf('student', { download: true })} className={btn}>
            {busy === 'student-download' ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileDown className="w-4 h-4" />}
            Student PDF
          </button>
          <button
            type="button"
            disabled={!html}
            onClick={() => downloadHtml(html, `${safeTitle} - ${tab === 'teacher' ? 'Answer Key' : 'Student'}.html`)}
            className={btn}
          >
            <Download className="w-4 h-4" />
            HTML
          </button>
        </div>
      </div>

      {notice && (
        <div className="mb-4 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">{notice}</div>
      )}

      {/* Preview of the stored copy. srcDoc keeps the API token out of the iframe. */}
      <div className="mb-6 bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
        {generating && (
          <div className="p-10 text-center text-gray-500 text-sm flex items-center justify-center gap-2">
            <Loader2 className="w-4 h-4 animate-spin" /> Still generating. This page updates when you reload.
          </div>
        )}
        {failed && (
          <div className="p-10 text-center text-red-600 text-sm">Generation failed{assignment.error ? `: ${assignment.error}` : '.'}</div>
        )}
        {!generating && !failed && html && (
          <iframe
            title={`${assignment.title} (${tab === 'teacher' ? 'answer key' : 'student'})`}
            srcDoc={html}
            sandbox="allow-same-origin"
            className="w-full bg-white"
            style={{ height: '85vh', border: 0 }}
          />
        )}
        {!generating && !failed && !html && (
          <div className="p-10 text-center text-gray-500 text-sm">No rendered copy is stored for this view.</div>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
          <div className="flex items-center gap-2 mb-2">
            <BookOpen className="w-4 h-4 text-indigo-600" />
            <span className="text-sm font-medium text-gray-700">Standards</span>
          </div>
          <div className="flex flex-wrap gap-1">
            {(assignment.standards_ids || []).map(code => (
              <span key={code} className="inline-block bg-indigo-50 text-indigo-700 text-xs px-2 py-0.5 rounded-full">
                {code}
              </span>
            ))}
          </div>
        </div>

        <div className={`rounded-xl border shadow-sm p-4 ${qaReport.approved ? 'bg-emerald-50 border-emerald-200' : 'bg-amber-50 border-amber-200'}`}>
          <div className="flex items-center gap-2 mb-2">
            {qaReport.approved
              ? <CheckCircle className="w-4 h-4 text-emerald-600" />
              : <AlertCircle className="w-4 h-4 text-amber-600" />}
            <span className={`text-sm font-medium ${qaReport.approved ? 'text-emerald-700' : 'text-amber-700'}`}>
              QA Score: {qaReport.score || 0}/100
            </span>
          </div>
          <p className={`text-xs ${qaReport.approved ? 'text-emerald-600' : 'text-amber-600'}`}>
            {qaReport.approved ? 'Content approved' : 'Content passed with notes'}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
          <p className="text-sm font-medium text-gray-700 mb-1">Details</p>
          <div className="text-xs text-gray-500 space-y-1">
            <p>Template: <span className="text-gray-700 capitalize">{assignment.output_template_id?.replace(/_/g, ' ')}</span></p>
            <p>Format: <span className="text-gray-700">{assignment.output_format}</span></p>
            <p>Theme: <span className="text-gray-700 capitalize">{assignment.design_theme?.replace(/_/g, ' ')}</span></p>
            {assignment.renderer && <p>Rendered by: <span className="text-gray-700">{assignment.renderer}</span></p>}
          </div>
        </div>
      </div>

      <div className="mb-6">
        <h2 className="text-xl font-semibold text-gray-900 mb-3">Questions</h2>
        <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-12">#</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Question</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-32">Answer</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-24">Difficulty</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 w-24">Standard</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {questions.map((q, i) => (
                <tr key={i} className="hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3 text-gray-400">{q.question_number || i + 1}</td>
                  <td className="px-4 py-3 text-gray-800">{q.question_text?.slice(0, 120)}</td>
                  <td className="px-4 py-3 text-emerald-700 font-medium">{String(q.answer ?? '').slice(0, 40)}</td>
                  <td className="px-4 py-3">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${
                      q.difficulty === 'easy' ? 'bg-emerald-50 text-emerald-700' :
                      q.difficulty === 'hard' ? 'bg-red-50 text-red-700' :
                      'bg-amber-50 text-amber-700'
                    }`}>
                      {q.difficulty}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-indigo-600">{q.standard_code}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
