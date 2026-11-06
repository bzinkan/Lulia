'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { BookOpen, Loader2, Sparkles } from 'lucide-react';
import { useClassContext } from '@/components/ClassContext';
import WorksheetFilters from '@/components/worksheets/WorksheetFilters';
import WorksheetCard from '@/components/worksheets/WorksheetCard';
import WorksheetPreviewModal from '@/components/worksheets/WorksheetPreviewModal';
import {
  downloadWorksheet,
  fetchWorksheetLibraryEnabled,
  friendlyError,
  getFacets,
  gradeLabel,
  listWorksheets,
  normalizeGrade,
  openInNewTab,
  previewWorksheet,
  useWorksheetInClass,
} from '@/lib/worksheetLibrary';

const EMPTY_FILTERS = { grade_band: '', grade_level: '', subject: '', unit_title: '', activity_type: '', q: '' };
const PAGE_SIZE = 60;

export default function WorksheetLibraryPage() {
  const { classes, activeClassId } = useClassContext();
  const activeClass = useMemo(() => (classes || []).find(c => c.class_id === activeClassId) || null, [classes, activeClassId]);

  const [enabled, setEnabled] = useState(null); // null = probing
  const [facets, setFacets] = useState(null);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [searchDraft, setSearchDraft] = useState('');
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);
  const [preview, setPreview] = useState(null); // { worksheet, variant, url, loading, error }
  const [classId, setClassId] = useState('');
  const [using, setUsing] = useState(null); // activity_id being used
  const [message, setMessage] = useState(null);
  const seededFromClass = useRef(false);

  useEffect(() => {
    fetchWorksheetLibraryEnabled().then(setEnabled);
  }, []);

  useEffect(() => {
    if (!enabled) return;
    getFacets().then(setFacets).catch(e => setError(friendlyError(e)));
  }, [enabled]);

  // Open on the active class's shelf (grade + subject) once; the teacher can widen it.
  useEffect(() => {
    if (seededFromClass.current || !activeClass) return;
    seededFromClass.current = true;
    setClassId(activeClass.class_id);
    setFilters(f => ({
      ...f,
      grade_level: normalizeGrade(activeClass.grade_level),
      subject: activeClass.subject || '',
    }));
  }, [activeClass]);

  // Debounced teacher-language search.
  useEffect(() => {
    const handle = setTimeout(() => {
      const q = searchDraft.trim();
      setFilters(f => (f.q === q ? f : { ...f, q }));
    }, 350);
    return () => clearTimeout(handle);
  }, [searchDraft]);

  const load = useCallback(async (offset = 0) => {
    const first = offset === 0;
    if (first) setLoading(true); else setLoadingMore(true);
    setError(null);
    try {
      const res = await listWorksheets({ ...filters, limit: PAGE_SIZE, offset });
      setItems(prev => (first ? res.worksheets || [] : [...prev, ...(res.worksheets || [])]));
      setTotal(res.total || 0);
    } catch (e) {
      setError(friendlyError(e, 'Could not load the worksheet library.'));
    } finally {
      setLoading(false);
      setLoadingMore(false);
    }
  }, [filters]);

  useEffect(() => {
    if (enabled) load(0);
  }, [enabled, load]);

  async function openPreview(worksheet, variant = 'student') {
    setMessage(null);
    setPreview({ worksheet, variant, url: null, loading: true, error: null });
    try {
      const res = await previewWorksheet(worksheet.activity_id, variant);
      setPreview(p => (p && p.worksheet.activity_id === worksheet.activity_id ? { ...p, url: res.url, loading: false } : p));
    } catch (e) {
      setPreview(p => (p ? { ...p, loading: false, error: friendlyError(e, 'Could not load the preview.') } : p));
    }
  }

  async function download(worksheet, format) {
    setError(null);
    try {
      await openInNewTab(async () => (await downloadWorksheet(worksheet.activity_id, format)).url);
    } catch (e) {
      setError(friendlyError(e, 'Could not prepare the download.'));
    }
  }

  async function useSheet(worksheet) {
    setUsing(worksheet.activity_id);
    setMessage(null);
    setError(null);
    try {
      const res = await useWorksheetInClass(worksheet.activity_id, { classId: classId || null });
      const target = classId ? (classes.find(c => c.class_id === classId)?.name || 'the class') : 'your assignments';
      setMessage(`Added "${res.title}" to ${target}. No credits used.`);
    } catch (e) {
      setError(friendlyError(e, 'Could not add the worksheet.'));
    } finally {
      setUsing(null);
    }
  }

  const availableGrades = useMemo(() => (facets?.grades || []).map(g => gradeLabel(g.grade_level)), [facets]);

  if (enabled === null) {
    return (
      <div className="flex items-center justify-center py-24 gap-2 text-[14px] font-bold" style={{ color: 'var(--text-mid)' }}>
        <Loader2 className="w-5 h-5 animate-spin" /> Opening the library…
      </div>
    );
  }

  if (!enabled) {
    return (
      <div className="max-w-xl mx-auto mt-16 rounded-2xl p-8 text-center" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <BookOpen className="w-8 h-8 mx-auto mb-3" style={{ color: 'var(--teal)' }} />
        <h1 className="font-serif text-[24px] mb-2" style={{ color: 'var(--text-dark)' }}>Worksheet Library</h1>
        <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
          The ready-made worksheet library is not switched on for your account yet.
        </p>
        <Link href="/dashboard" className="inline-block mt-4 text-[13px] font-bold" style={{ color: 'var(--teal)' }}>Back to dashboard</Link>
      </div>
    );
  }

  return (
    <div className="max-w-[1400px] mx-auto">
      <header className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-serif text-[30px] leading-tight" style={{ color: 'var(--text-dark)' }}>Worksheet Library</h1>
          <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
            Ready-made lessons, reviews, quizzes and unit tests. Preview, print, download, or add one to a class. No credits.
          </p>
        </div>
        <div className="flex items-center gap-2 text-[13px] font-bold" style={{ color: 'var(--text-light)' }}>
          <Sparkles className="w-4 h-4" style={{ color: 'var(--mustard)' }} />
          {loading ? 'Loading…' : `${total.toLocaleString()} worksheet${total === 1 ? '' : 's'}`}
          {activeClass && <span>· opened on {gradeLabel(activeClass.grade_level)} {activeClass.subject}</span>}
        </div>
      </header>

      {(message || error) && (
        <div
          className="mb-4 rounded-xl px-4 py-2.5 text-[13px] font-bold"
          style={{
            background: error ? 'var(--red-bg)' : 'var(--green-bg)',
            color: error ? 'var(--red)' : 'var(--green-text)',
            border: '1px solid var(--border)',
          }}
        >
          {error || message}
        </div>
      )}

      <div className="grid gap-5 md:grid-cols-[272px_1fr]">
        <WorksheetFilters
          facets={facets}
          filters={filters}
          onChange={setFilters}
          searchDraft={searchDraft}
          onSearchDraft={setSearchDraft}
          onSearchSubmit={() => setFilters(f => ({ ...f, q: searchDraft.trim() }))}
        />

        <section>
          {loading ? (
            <div className="flex items-center justify-center py-24 gap-2 text-[14px] font-bold" style={{ color: 'var(--text-mid)' }}>
              <Loader2 className="w-5 h-5 animate-spin" /> Finding worksheets…
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-2xl p-8 text-center" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
              <h2 className="font-serif text-[20px] mb-2" style={{ color: 'var(--text-dark)' }}>Nothing on this shelf yet</h2>
              <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
                {filters.q ? `No worksheets match “${filters.q}”. ` : ''}
                Today the library covers {availableGrades.length ? availableGrades.join(', ') : 'elementary grades'}. Middle and high school shelves are being built.
              </p>
              <button
                type="button"
                onClick={() => { setSearchDraft(''); setFilters(EMPTY_FILTERS); }}
                className="mt-4 rounded-lg px-4 py-2 text-[13px] font-bold text-white"
                style={{ background: 'var(--teal)' }}
              >
                Browse everything
              </button>
            </div>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {items.map(ws => (
                  <WorksheetCard
                    key={ws.activity_id}
                    worksheet={ws}
                    onPreview={w => openPreview(w, 'student')}
                    onDownload={download}
                    onUse={useSheet}
                    busy={using === ws.activity_id}
                  />
                ))}
              </div>
              {items.length < total && (
                <div className="flex justify-center mt-6">
                  <button
                    type="button"
                    disabled={loadingMore}
                    onClick={() => load(items.length)}
                    className="rounded-lg px-5 py-2 text-[13px] font-bold disabled:opacity-60"
                    style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
                  >
                    {loadingMore ? 'Loading…' : `Show more (${total - items.length} left)`}
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      </div>

      {preview && (
        <WorksheetPreviewModal
          worksheet={preview.worksheet}
          url={preview.url}
          variant={preview.variant}
          loading={preview.loading}
          error={preview.error}
          onVariantChange={v => openPreview(preview.worksheet, v)}
          onClose={() => setPreview(null)}
          onDownload={download}
          onUse={useSheet}
          classes={classes}
          classId={classId}
          onClassChange={setClassId}
          using={using === preview.worksheet.activity_id}
          message={message}
        />
      )}
    </div>
  );
}
