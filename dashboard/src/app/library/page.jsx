'use client';
import { useState, useEffect, useRef } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { Loader2, CheckCircle, AlertTriangle, X, RefreshCw, Pencil, Save } from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { uploadText } from '@/lib/standardsShelf.mjs';
import ImportedReports from '@/components/report-share/ImportedReports';
import CreatedWork from '@/components/library/CreatedWork';
import {enabledReportFolders} from '@/lib/growthReportLinks.mjs';
import {useReportShareConfig} from '@/lib/useReportShareConfig';
import { plainError } from '@/lib/plainError.mjs';

const UPLOAD_TYPES = [
  {
    id: 'standards',
    label: 'Upload Standards',
    desc: 'Custom school or diocese standards',
    icon: 'star.png',
    endpoint: '/api/v1/upload/standards',
    accept: '.json,.pdf,.docx,.txt',
    accent: 'var(--coral)',
  },
  {
    id: 'curriculum',
    label: 'Upload Curriculum',
    desc: 'Pacing guides, scope & sequence',
    icon: 'calendar.png',
    endpoint: '/api/v1/upload/curriculum',
    accept: '.pdf,.docx,.txt',
    accent: 'var(--sage)',
  },
  {
    id: 'materials',
    label: 'Upload Materials',
    desc: 'Textbooks, lesson plans and sheets for Lulia to learn from',
    icon: 'document.png',
    endpoint: '/api/v1/upload/materials',
    accept: '.pdf,.docx,.txt',
    accent: 'var(--mustard)',
  },
];

const STATUS_STYLES = {
  complete: { bg: 'var(--green-bg, #DCFCE7)', color: 'var(--green-text, #16A34A)' },
  failed:   { bg: 'var(--red-bg, #FEF2F2)', color: '#EF4444' },
  pending:  { bg: 'var(--amber-bg, #FEF3C7)', color: 'var(--amber, #D97706)' },
};

export default function ContentLibrary() {
  const { teacherId, activeClassId, activeClass, environment } = useClassContext();
  const config = useReportShareConfig();
  const [showReports,setShowReports] = useState(false);
  const reportFolders = enabledReportFolders(config);
  const [sources, setSources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(null);        // which type is uploading
  const [validating, setValidating] = useState(null);      // which type is validating
  const [validationResult, setValidationResult] = useState(null);
  const [pendingFile, setPendingFile] = useState(null);     // file awaiting validation confirm
  const [pendingType, setPendingType] = useState(null);
  const [uploadResult, setUploadResult] = useState(null);
  const [error, setError] = useState(null);
  const [sourcesFailed, setSourcesFailed] = useState(false);
  const [dna, setDna] = useState(null);
  const [analyzingDna, setAnalyzingDna] = useState(false);
  const fileRefs = useRef({});

  useEffect(() => { loadSources(); }, [activeClassId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (activeClassId) loadDna(); }, [activeClassId]);

  async function loadSources() {
    setSourcesFailed(false);
    try {
      const data = await apiFetch('/api/v1/knowledge/sources');
      // Only show sources the teacher explicitly uploaded through the UI
      // Exclude system-ingested content (openstax, oer_textbook, teacher_reference, teacher_archive, loc)
      // and what was uploaded for another class. One with no class is used in every class.
      const teacherUploaded = (data.sources || []).filter(
        s => ['materials', 'curriculum'].includes(s.upload_lane) && (!s.class_id || s.class_id === activeClassId)
      );
      setSources(teacherUploaded);
    } catch {
      // A list that did not load is not an empty one (Phase 141).
      setSourcesFailed(true);
    } finally {
      setLoading(false);
    }
  }

  async function loadDna() {
    if (!activeClassId) return;
    try {
      const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna`);
      setDna(data.status === 'missing' ? null : data);
    } catch {
      setDna(null);
    }
  }

  async function analyzeDna() {
    if (!activeClassId) return;
    setAnalyzingDna(true);
    try {
      const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna/analyze`, { method: 'POST' });
      setDna(data);
    } catch (e) {
      setError(plainError(e));
    } finally {
      setAnalyzingDna(false);
    }
  }

  async function updateDna(edits) {
    if (!activeClassId) return;
    const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna`, {
      method: 'PUT',
      body: JSON.stringify({ edits }),
    });
    setDna(data);
  }

  async function handleFileSelected(type, file) {
    // Step 1: Validate with Haiku before uploading
    setValidating(type.id);
    setValidationResult(null);
    setUploadResult(null);
    setError(null);

    const formData = new FormData();
    formData.append('file', file);
    formData.append('upload_type', type.id);

    try {
      const result = await apiUpload('/api/v1/upload/validate', formData);
      setValidationResult(result);

      if (result.proceed) {
        // Validation passed — proceed to upload
        setPendingFile(file);
        setPendingType(type);
      } else {
        // Validation failed — show warning, let user decide
        setPendingFile(file);
        setPendingType(type);
      }
    } catch (e) {
      // Validation endpoint failed — allow upload anyway
      setPendingFile(file);
      setPendingType(type);
      setValidationResult({
        valid: true,
        confidence: 0.5,
        detected_type: type.id,
        message: 'Validation check unavailable — you can proceed with upload.',
        proceed: true,
      });
    } finally {
      setValidating(null);
    }
  }

  async function proceedWithUpload() {
    if (!pendingFile || !pendingType) return;
    const type = pendingType;
    const file = pendingFile;

    setUploading(type.id);
    setValidationResult(null);
    setPendingFile(null);
    setPendingType(null);

    const formData = new FormData();
    formData.append('file', file);

    if (type.id === 'curriculum') {
      if (!activeClassId) {
        setError('Select a class before uploading a curriculum.');
        setUploading(null);
        return;
      }
      formData.append('class_id', activeClassId);
      formData.append('subject', activeClass?.subject || '');
      formData.append('grade_level', activeClass?.grade_level || '');
      formData.append('teacher_id', teacherId);
    } else if (type.id === 'materials') {
      formData.append('teacher_id', teacherId);
      formData.append('subject', activeClass?.subject || '');
      formData.append('grade_level', activeClass?.grade_level || '');
      if (activeClassId) {
        formData.append('class_id', activeClassId);
        formData.append('scope', 'class');
      }
    }

    try {
      const data = await apiUpload(type.endpoint, formData);
      setUploadResult(data);
      loadSources();
      if (activeClassId && ['materials', 'curriculum'].includes(type.id)) {
        analyzeDna();
      }
    } catch (e) {
      setError(plainError(e));
    } finally {
      setUploading(null);
    }
  }

  function cancelUpload() {
    setPendingFile(null);
    setPendingType(null);
    setValidationResult(null);
  }

  return (
    <div className="max-w-[1200px] mx-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="font-serif text-[26px]" style={{ color: 'var(--text-dark)' }}>
          Content Library
        </h1>
        <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
          Find your created work, uploads, and teaching references
        </p>
      </div>

      <CreatedWork key={activeClassId} classId={activeClassId} className={activeClass?.name} allowUnfiled={environment !== 'high_school'} />

      {/* Upload cards */}
      {reportFolders.length > 0 && <details className="mb-5 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-4"
        onToggle={e => setShowReports(e.currentTarget.open)}>
        <summary className="cursor-pointer font-serif text-xl">Imported reports</summary>
        {showReports && <div className="mt-3"><ImportedReports key={activeClassId} classId={activeClassId} className={activeClass?.name} folders={reportFolders}/></div>}
      </details>}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
        {UPLOAD_TYPES.map(type => {
          const isUploading = uploading === type.id;
          const isValidating = validating === type.id;
          const isBusy = isUploading || isValidating;
          return (
            <div key={type.id}>
              <input
                type="file"
                ref={el => fileRefs.current[type.id] = el}
                accept={type.accept}
                className="hidden"
                onChange={e => {
                  if (e.target.files[0]) handleFileSelected(type, e.target.files[0]);
                  e.target.value = '';
                }}
              />
              <button
                onClick={() => fileRefs.current[type.id]?.click()}
                disabled={isBusy}
                className="hover-lift w-full flex flex-col items-center gap-3 p-6 rounded-card transition-all disabled:opacity-50"
                style={{
                  background: 'var(--warm-card)',
                  border: '2px dashed var(--border)',
                }}
              >
                {isBusy ? (
                  <div className="w-12 h-12 flex items-center justify-center">
                    <Loader2
                      className="w-8 h-8 animate-spin"
                      style={{ color: type.accent }}
                    />
                  </div>
                ) : (
                  <Image
                    src={`/icons/${type.icon}`}
                    alt=""
                    width={48}
                    height={48}
                    style={{ opacity: 0.85 }}
                  />
                )}
                <span className="font-bold text-[14px]" style={{ color: 'var(--text-dark)' }}>
                  {type.label}
                </span>
                <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                  {isValidating ? 'Checking document...' : isUploading ? 'Processing...' : type.desc}
                </span>
              </button>
            </div>
          );
        })}
      </div>

      <p className="text-[13px] -mt-5 mb-8" style={{ color: 'var(--text-mid)' }}>
        Want a worksheet of your own graded?{' '}
        <Link href="/create?upload=1" className="font-bold" style={{ color: 'var(--coral)' }}>Upload my own worksheet</Link>
      </p>

      {activeClassId && (
        <ClassroomDnaPanel
          dna={dna}
          activeClass={activeClass}
          analyzing={analyzingDna}
          onAnalyze={analyzeDna}
          onSave={updateDna}
        />
      )}

      {/* Validation result modal */}
      {validationResult && pendingFile && (
        <div
          className="rounded-card p-5 mb-6"
          style={{
            background: validationResult.valid ? 'var(--green-bg, #DCFCE7)' : '#FEF3C7',
            border: `1px solid ${validationResult.valid ? 'var(--green-text, #16A34A)' : 'var(--amber, #D97706)'}`,
          }}
        >
          <div className="flex items-start gap-3">
            {validationResult.valid ? (
              <CheckCircle className="w-5 h-5 flex-shrink-0 mt-0.5" style={{ color: 'var(--green-text, #16A34A)' }} />
            ) : (
              <AlertTriangle className="w-5 h-5 flex-shrink-0 mt-0.5" style={{ color: 'var(--amber, #D97706)' }} />
            )}
            <div className="flex-1">
              <div className="font-bold text-[14px]" style={{ color: 'var(--text-dark)' }}>
                {validationResult.valid ? 'Document verified' : 'Document mismatch'}
              </div>
              <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
                {validationResult.message}
              </p>
              {!validationResult.valid && validationResult.detected_type && (
                <p className="text-[12px] mt-1" style={{ color: 'var(--text-light)' }}>
                  This looks more like: <strong>{validationResult.detected_type}</strong>
                  {validationResult.confidence && ` (${Math.round(validationResult.confidence * 100)}% confidence)`}
                </p>
              )}
              {validationResult.format_info && (
                <p className="text-[11px] mt-1" style={{ color: 'var(--text-light)' }}>
                  {validationResult.format_info}
                </p>
              )}
              <div className="flex gap-3 mt-3">
                {!validationResult.hard_reject && (
                  <button
                    onClick={proceedWithUpload}
                    className="px-4 py-2 rounded-xl text-[13px] font-semibold text-white"
                    style={{ background: validationResult.valid ? 'var(--sage)' : 'var(--amber, #D97706)' }}
                  >
                    {validationResult.valid ? 'Upload now' : 'Upload anyway'}
                  </button>
                )}
                <button
                  onClick={cancelUpload}
                  className="px-4 py-2 rounded-xl text-[13px] font-semibold"
                  style={{ color: 'var(--text-mid)', background: 'var(--warm-card)', border: '1px solid var(--border)' }}
                >
                  {validationResult.hard_reject ? 'Choose a different file' : 'Cancel'}
                </button>
              </div>
            </div>
            <button onClick={cancelUpload} style={{ color: 'var(--text-light)' }}>
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Upload success */}
      {uploadResult && (
        <div
          className="rounded-card p-4 mb-6"
          style={{ background: 'var(--green-bg, #DCFCE7)', border: '1px solid var(--green-text, #16A34A)' }}
        >
          <div className="flex items-center gap-2" style={{ color: 'var(--green-text, #16A34A)' }}>
            <CheckCircle className="w-5 h-5" />
            <span className="font-bold text-[14px]">Upload successful</span>
          </div>
          <p className="text-[13px] mt-1" style={{ color: 'var(--green-text, #16A34A)' }}>
            {uploadResult.standards_loaded ? `${uploadText(uploadResult)} See them on Curriculum, under My Standards.` : ''}
            {uploadResult.chunk_count ? `${uploadResult.chunk_count} chunks created` : ''}
            {uploadResult.calendar_entries ? `, ${uploadResult.calendar_entries} calendar entries` : ''}
          </p>
        </div>
      )}

      {/* Upload error */}
      {error && (
        <div
          className="rounded-card p-4 mb-6"
          style={{ background: 'var(--red-bg, #FEF2F2)', border: '1px solid #EF4444' }}
        >
          <div className="flex items-center gap-2" style={{ color: '#EF4444' }}>
            <AlertTriangle className="w-5 h-5" />
            <span className="font-bold text-[14px]">Upload failed</span>
          </div>
          <p className="text-[13px] mt-1" style={{ color: '#EF4444' }}>{error}</p>
        </div>
      )}

      {/* Sources list */}
      <h2 className="font-serif text-[20px] mb-3" style={{ color: 'var(--text-dark)' }}>
        Uploaded Sources
      </h2>

      {loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map(i => (
            <div
              key={i}
              className="h-16 rounded-card animate-pulse"
              style={{ background: 'var(--border)' }}
            />
          ))}
        </div>
      ) : sourcesFailed ? (
        <div role="alert" className="rounded-card text-center py-10 px-4" style={{ background: "var(--warm-card)", border: "1px solid var(--border)" }}>
          <p className="text-[15px] font-bold" style={{ color: "var(--text-dark)" }}>Your uploads didn&apos;t load</p>
          <p className="text-[13px] mt-1" style={{ color: "var(--text-mid)" }}>Everything you uploaded is still saved. Check your connection, then try again.</p>
          <button type="button" onClick={() => { setLoading(true); loadSources(); }} className="mt-3 rounded-full px-4 py-2 text-[13px] font-bold action-primary">Try again</button>
        </div>
      ) : sources.length === 0 ? (
        <div
          className="rounded-card text-center py-12"
          style={{
            background: 'var(--warm-card)',
            border: '1px solid var(--border)',
          }}
        >
          <Image
            src="/icons/book.png"
            alt=""
            width={48}
            height={48}
            className="mx-auto mb-4"
            style={{ opacity: 0.5 }}
          />
          <h3 className="font-serif text-[18px] mb-1" style={{ color: 'var(--text-dark)' }}>
            No sources uploaded yet
          </h3>
          <p className="text-[13px]" style={{ color: 'var(--text-light)' }}>
            Upload curriculum guides or teaching materials to build your Knowledge Base
          </p>
        </div>
      ) : (
        <div
          className="rounded-card overflow-hidden"
          style={{
            background: 'var(--warm-card)',
            border: '1px solid var(--border)',
          }}
        >
          <table className="w-full text-[13px]">
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border)' }}>
                {['Name', 'Type', 'Subject', 'Status', 'Uploaded'].map(h => (
                  <th
                    key={h}
                    className="text-left px-4 py-3 font-semibold text-[11px] uppercase tracking-wider"
                    style={{ color: 'var(--text-light)' }}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sources.map(s => {
                const statusStyle = STATUS_STYLES[s.processing_status] || STATUS_STYLES.pending;
                return (
                  <tr
                    key={s.source_id}
                    className="transition-colors"
                    style={{ borderBottom: '1px solid var(--border)' }}
                    onMouseEnter={e => e.currentTarget.style.background = 'var(--cream)'}
                    onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
                  >
                    <td className="px-4 py-3 font-semibold" style={{ color: 'var(--text-dark)' }}>
                      {s.name}
                    </td>
                    <td className="px-4 py-3 uppercase text-[11px]" style={{ color: 'var(--text-mid)' }}>
                      {s.file_type}
                    </td>
                    <td className="px-4 py-3" style={{ color: 'var(--text-mid)' }}>
                      {s.subject || '—'}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold"
                        style={{ background: statusStyle.bg, color: statusStyle.color }}
                      >
                        {s.processing_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-[11px]" style={{ color: 'var(--text-light)' }}>
                      {new Date(s.uploaded_at).toLocaleDateString()}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ClassroomDnaPanel({ dna, activeClass, analyzing, onAnalyze, onSave }) {
  const [editing, setEditing] = useState(false);
  const [headline, setHeadline] = useState('');
  const [lines, setLines] = useState('');
  const summary = dna?.summary_json;

  useEffect(() => {
    setHeadline(summary?.headline || '');
    setLines((summary?.what_lulia_learned || []).join('\n'));
  }, [summary?.headline, summary?.what_lulia_learned]);

  async function save() {
    await onSave({
      headline: headline.trim(),
      what_lulia_learned: lines.split('\n').map(s => s.trim()).filter(Boolean),
    });
    setEditing(false);
  }

  return (
    <section
      className="rounded-card p-5 mb-8"
      style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}
    >
      <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
        <div>
          <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>
            What Lulia learned
          </h2>
          <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
            {activeClass?.name || 'This class'} DNA is used by Next Week packs and quality checks.
          </p>
        </div>
        <div className="flex gap-2">
          {summary && !editing && (
            <button onClick={() => setEditing(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
              style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
              <Pencil className="w-3.5 h-3.5" /> Edit
            </button>
          )}
          <button onClick={onAnalyze} disabled={analyzing}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
            style={{ background: 'var(--cream)', color: 'var(--coral)', border: '1px solid var(--border)' }}>
            {analyzing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
            Analyze
          </button>
        </div>
      </div>

      {!summary ? (
        <div className="mt-4 rounded-xl p-4" style={{ background: 'var(--cream)' }}>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
            Upload a pacing guide and 3-10 sample worksheets, quizzes, slides, or lesson plans.
            Then Lulia will summarize the class style, pacing, scaffolds, and standards it found.
          </p>
        </div>
      ) : editing ? (
        <div className="mt-4 space-y-3">
          <label className="block text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
            Summary headline
            <input value={headline} onChange={e => setHeadline(e.target.value)}
              className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
              style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
          </label>
          <label className="block text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
            Learned notes
            <textarea value={lines} onChange={e => setLines(e.target.value)} rows={6}
              className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
              style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
          </label>
          <div className="flex gap-2">
            <button onClick={save}
              className="action-primary inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13px] font-bold">
              <Save className="w-4 h-4" /> Save
            </button>
            <button onClick={() => setEditing(false)}
              className="px-4 py-2 rounded-xl text-[13px] font-bold"
              style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 lg:grid-cols-[1.2fr_0.8fr] gap-4">
          <div className="rounded-xl p-4" style={{ background: 'var(--cream)' }}>
            <p className="text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>
              {summary.headline}
            </p>
            <div className="mt-3 space-y-2">
              {(summary.what_lulia_learned || []).map(line => (
                <div key={line} className="flex items-start gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
                  <CheckCircle className="w-4 h-4 flex-shrink-0 mt-0.5" style={{ color: 'var(--sage)' }} />
                  <span>{line}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="rounded-xl p-4" style={{ background: 'rgba(216,108,82,0.08)', border: '1px solid rgba(216,108,82,0.25)' }}>
            <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--coral)' }}>
              Next best action
            </div>
            <p className="text-[14px] mt-2" style={{ color: 'var(--text-dark)' }}>
              {summary.next_best_action || 'Build next week’s lesson pack.'}
            </p>
            <div className="mt-3 text-[12px]" style={{ color: 'var(--text-mid)' }}>
              Sources analyzed: <strong>{dna.sources_analyzed || 0}</strong>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
