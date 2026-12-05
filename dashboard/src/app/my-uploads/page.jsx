'use client';
import { useCallback, useEffect, useState } from 'react';
import { Upload, Trash2, Eye, Share2, Lock, Loader2, FileText } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import UploadModal, { parseApiError } from '@/components/UploadModal';

export default function MyUploadsPage() {
  const { activeClass } = useClassContext();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);      // id currently sharing/deleting
  const [showUpload, setShowUpload] = useState(false);
  const [preview, setPreview] = useState(null);    // { title, html }
  const [previewLoading, setPreviewLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const res = await apiFetch('/api/v1/assignments/mine?output_template_id=uploaded_resource&limit=200');
      setItems(res.items || []);
    } catch (e) {
      setError(e.message || 'Could not load your uploads.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function handleDelete(item) {
    if (!confirm(`Delete “${item.title}”? This removes it from your library${item.visibility === 'public' ? ' and the community' : ''}. This can’t be undone.`)) return;
    setBusyId(item.assignment_id); setError(null);
    try {
      await apiFetch(`/api/v1/assignments/${item.assignment_id}`, { method: 'DELETE' });
      setItems(prev => prev.filter(x => x.assignment_id !== item.assignment_id));
    } catch (e) {
      setError(parseApiError(e.message) || 'Delete failed.');
    } finally {
      setBusyId(null);
    }
  }

  async function handleShareToggle(item) {
    const goingPublic = item.visibility !== 'public';
    if (goingPublic && !confirm(
      `Share “${item.title}” to the community?\n\nConfirm you created this (or have the right to share it) and it contains no student names or private information. Shared content is automatically safety-checked.`
    )) return;
    setBusyId(item.assignment_id); setError(null);
    try {
      const res = await apiFetch(`/api/v1/assignments/${item.assignment_id}/share`, {
        method: 'POST',
        body: JSON.stringify({ make_public: goingPublic, owns_rights: goingPublic }),
      });
      if (res.status === 'pending_review') {
        setError(null);
        alert('⏳ Submitted for review — it appears in the community once approved.');
        // stays private until approved
      } else {
        setItems(prev => prev.map(x =>
          x.assignment_id === item.assignment_id ? { ...x, visibility: goingPublic ? 'public' : 'private' } : x
        ));
      }
    } catch (e) {
      // 400 BLOCK comes back as a thrown error with the moderation reason.
      setError(`Couldn’t share “${item.title}”: ${parseApiError(e.message)}`);
    } finally {
      setBusyId(null);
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
            <Upload className="w-6 h-6 text-orange-500" /> My Uploads
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Worksheets and docs you’ve uploaded. Share them to the community, or remove them anytime.
          </p>
        </div>
        <button
          onClick={() => setShowUpload(true)}
          className="shrink-0 inline-flex items-center gap-2 bg-orange-500 hover:bg-orange-600 text-white px-4 py-2 rounded-lg text-sm font-medium"
        >
          <Upload className="w-4 h-4" /> Upload new
        </button>
      </div>

      {error && <div className="mb-4 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>}

      {loading ? (
        <div className="flex items-center gap-2 text-gray-500 py-12"><Loader2 className="w-5 h-5 animate-spin" /> Loading…</div>
      ) : items.length === 0 ? (
        <div className="text-center py-16 text-gray-400">
          <FileText className="w-10 h-10 mx-auto mb-3 opacity-40" />
          <p>You haven’t uploaded anything yet.</p>
          <p className="text-xs mt-1">Upload a worksheet (PDF/Word) or a Google Docs/Slides link to get started.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map(item => {
            const isPublic = item.visibility === 'public';
            const busy = busyId === item.assignment_id;
            return (
              <div key={item.assignment_id} className="bg-white rounded-xl border border-gray-200 shadow-sm p-4 flex flex-col">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-medium text-gray-900 line-clamp-2">{item.title}</h3>
                  {isPublic
                    ? <span className="shrink-0 text-[11px] font-medium px-2 py-0.5 rounded-full bg-green-50 text-green-700 border border-green-200">Shared</span>
                    : <span className="shrink-0 text-[11px] font-medium px-2 py-0.5 rounded-full bg-gray-50 text-gray-500 border border-gray-200">Private</span>}
                </div>
                <div className="text-xs text-gray-400 mt-2 flex items-center justify-between">
                  <span>{item.created_at ? new Date(item.created_at).toLocaleDateString() : 'Uploaded'}</span>
                  {isPublic && <span>{item.use_count || 0} uses</span>}
                </div>
                <div className="flex gap-2 mt-4">
                  <button
                    onClick={() => handlePreview(item)}
                    className="inline-flex items-center justify-center gap-1 border border-gray-300 hover:bg-gray-50 text-gray-700 px-3 py-2 rounded-lg text-sm"
                    title="Preview"
                  >
                    <Eye className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => handleShareToggle(item)}
                    disabled={busy}
                    className={`flex-1 inline-flex items-center justify-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50 ${
                      isPublic
                        ? 'border border-gray-300 hover:bg-gray-50 text-gray-700'
                        : 'bg-orange-500 hover:bg-orange-600 text-white'}`}
                  >
                    {busy ? <Loader2 className="w-4 h-4 animate-spin" />
                      : isPublic ? <><Lock className="w-4 h-4" /> Unshare</>
                      : <><Share2 className="w-4 h-4" /> Share</>}
                  </button>
                  <button
                    onClick={() => handleDelete(item)}
                    disabled={busy}
                    className="inline-flex items-center justify-center border border-gray-300 hover:bg-red-50 hover:border-red-200 text-gray-400 hover:text-red-500 px-3 py-2 rounded-lg disabled:opacity-50"
                    title="Delete"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            );
          })}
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
          onUploaded={() => load()}
          onShared={() => { setShowUpload(false); load(); }}
        />
      )}
    </div>
  );
}
