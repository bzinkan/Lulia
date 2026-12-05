'use client';
import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Users, Copy, Eye, Loader2, Upload } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import UploadModal from '@/components/UploadModal';

export default function CommunityPage() {
  const router = useRouter();
  const { activeClass } = useClassContext();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [usingId, setUsingId] = useState(null);
  const [preview, setPreview] = useState(null); // { title, html }
  const [previewLoading, setPreviewLoading] = useState(false);
  const [showUpload, setShowUpload] = useState(false);

  // Seed the browse from the active class (tab) so each environment shows its
  // own slice of the community library.
  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const params = new URLSearchParams({ limit: '48' });
      if (activeClass?.grade_level != null) params.set('grade_level', String(activeClass.grade_level));
      if (activeClass?.subject) params.set('subject', activeClass.subject);
      const res = await apiFetch(`/api/v1/assignments/community?${params.toString()}`);
      setItems(res.items || []);
    } catch (e) {
      setError(e.message || 'Could not load community library.');
    } finally {
      setLoading(false);
    }
  }, [activeClass?.class_id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { load(); }, [load]);

  async function handleUse(item) {
    setUsingId(item.assignment_id);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/assignments/${item.assignment_id}/use`, {
        method: 'POST',
        body: JSON.stringify({ class_id: activeClass?.class_id || null }),
      });
      router.push(`/assignments/${res.assignment_id}`);
    } catch (e) {
      setError(e.message);
      setUsingId(null);
    }
  }

  async function handlePreview(item) {
    setPreview({ title: item.title, html: '' });
    setPreviewLoading(true);
    try {
      const d = await apiFetch(`/api/v1/assignments/${item.assignment_id}`);
      setPreview({ title: item.title, html: d.student_html || '<p style="padding:1rem">No preview available.</p>' });
    } catch (e) {
      setPreview({ title: item.title, html: `<p style="padding:1rem;color:#b91c1c">${e.message}</p>` });
    } finally {
      setPreviewLoading(false);
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900 flex items-center gap-2">
            <Users className="w-6 h-6 text-orange-500" /> Community Library
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            {activeClass
              ? <>Worksheets shared by other teachers for <span className="font-medium text-gray-700">Grade {activeClass.grade_level} {activeClass.subject}</span> — use any one free.</>
              : 'Worksheets shared by other teachers — use any one free.'}
          </p>
        </div>
        <button
          onClick={() => setShowUpload(true)}
          className="shrink-0 inline-flex items-center gap-2 bg-orange-500 hover:bg-orange-600 text-white px-4 py-2 rounded-lg text-sm font-medium"
        >
          <Upload className="w-4 h-4" /> Upload &amp; share your own
        </button>
      </div>

      {error && <div className="mb-4 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>}

      {loading ? (
        <div className="flex items-center gap-2 text-gray-500 py-12"><Loader2 className="w-5 h-5 animate-spin" /> Loading…</div>
      ) : items.length === 0 ? (
        <div className="text-center py-16 text-gray-400">
          <Users className="w-10 h-10 mx-auto mb-3 opacity-40" />
          <p>No community worksheets yet for this grade + subject.</p>
          <p className="text-xs mt-1">Generate something great — or upload your own — and hit “Share to community” to be the first.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map(item => (
            <div key={item.assignment_id} className="bg-white rounded-xl border border-gray-200 shadow-sm p-4 flex flex-col">
              <h3 className="font-medium text-gray-900 line-clamp-2">{item.title}</h3>
              <div className="text-xs text-gray-500 mt-1 capitalize">{(item.output_template_id || '').replace(/_/g, ' ')}</div>
              <div className="text-xs text-gray-400 mt-2 flex items-center justify-between">
                <span>by {item.author_name || 'a teacher'}</span>
                <span>{item.use_count || 0} uses</span>
              </div>
              <div className="flex gap-2 mt-4">
                <button
                  onClick={() => handleUse(item)}
                  disabled={usingId === item.assignment_id}
                  className="flex-1 inline-flex items-center justify-center gap-1 bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white px-3 py-2 rounded-lg text-sm font-medium"
                >
                  {usingId === item.assignment_id ? <Loader2 className="w-4 h-4 animate-spin" /> : <Copy className="w-4 h-4" />} Use
                </button>
                <button
                  onClick={() => handlePreview(item)}
                  className="inline-flex items-center justify-center gap-1 border border-gray-300 hover:bg-gray-50 text-gray-700 px-3 py-2 rounded-lg text-sm"
                >
                  <Eye className="w-4 h-4" /> Preview
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {preview && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4" onClick={() => setPreview(null)}>
          <div className="bg-white rounded-xl w-full max-w-3xl max-h-[85vh] overflow-hidden flex flex-col" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between px-4 py-3 border-b">
              <h3 className="font-medium text-gray-900">{preview.title}</h3>
              <button onClick={() => setPreview(null)} className="text-gray-400 hover:text-gray-700 text-sm">Close</button>
            </div>
            <div className="flex-1 overflow-auto p-1">
              {previewLoading
                ? <div className="flex items-center gap-2 text-gray-500 p-6"><Loader2 className="w-5 h-5 animate-spin" /> Loading…</div>
                : <iframe sandbox="" srcDoc={preview.html} className="w-full min-h-[60vh] rounded-lg" title="Preview" />}
            </div>
          </div>
        </div>
      )}

      {showUpload && (
        <UploadModal
          activeClass={activeClass}
          onClose={() => setShowUpload(false)}
          onShared={() => { setShowUpload(false); load(); }}
        />
      )}
    </div>
  );
}
