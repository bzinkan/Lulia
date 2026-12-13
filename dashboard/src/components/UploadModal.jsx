'use client';
import { useId, useState } from 'react';
import GoogleIcon from '@/components/GoogleIcon';
import { Loader2, Upload, X } from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { useCloseGuard } from '@/components/CloseGuard';
import { hasEntries } from '@/lib/closeGuard.mjs';

// ---------------------------------------------------------------------------
// UploadModal — a teacher uploads their OWN worksheet (PDF/DOCX/TXT) or pastes a
// Google Docs/Slides link, optionally sharing it to the community. Sharing runs
// the safety gate, so the result can be:
//   approved → public · held for review (202) · blocked (400, reason shown).
// Shared between the Community page and the My Uploads page.
// onUploaded(assignment) fires after a successful upload (for list refresh).
// onShared() fires after a successful publish-to-community.
// ---------------------------------------------------------------------------
export default function UploadModal({ activeClass, onClose, onUploaded, onShared }) {
  const [file, setFile] = useState(null);
  const googleUrlId = useId();
  const [googleUrl, setGoogleUrl] = useState('');
  const [title, setTitle] = useState('');
  const [shareToCommunity, setShareToCommunity] = useState(true);
  const [ownsRights, setOwnsRights] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null); // { kind: 'error'|'ok'|'review', text }
  const [uploaded, setUploaded] = useState(false);
  const { requestClose, guard } = useCloseGuard(!uploaded && hasEntries({ file, googleUrl, title }), onClose, { what: 'this upload' });

  async function submit() {
    setMsg(null);
    if (!file && !googleUrl.trim()) {
      setMsg({ kind: 'error', text: 'Choose a file or paste a Google Docs/Slides link.' });
      return;
    }
    if (shareToCommunity && !ownsRights) {
      setMsg({ kind: 'error', text: 'Confirm you created this (or have the right to share it) before sharing.' });
      return;
    }
    setBusy(true);
    try {
      // 1) Upload → stored as a completed, private resource in the teacher's library.
      const fd = new FormData();
      if (file) fd.append('file', file);
      if (googleUrl.trim()) fd.append('google_url', googleUrl.trim());
      if (title.trim()) fd.append('title', title.trim());
      if (activeClass?.class_id) fd.append('class_id', activeClass.class_id);
      if (activeClass?.grade_level != null) fd.append('grade_level', String(activeClass.grade_level));
      if (activeClass?.subject) fd.append('subject', activeClass.subject);
      const up = await apiUpload('/api/v1/assignments/upload', fd);
      setUploaded(true);
      onUploaded?.(up);

      if (!shareToCommunity) {
        setMsg({ kind: 'ok', text: 'Saved to your library.' });
        setBusy(false);
        return;
      }

      // 2) Share → safety gate runs on the extracted text.
      try {
        const sh = await apiFetch(`/api/v1/assignments/${up.assignment_id}/share`, {
          method: 'POST',
          body: JSON.stringify({ make_public: true, owns_rights: true }),
        });
        if (sh.status === 'pending_review') {
          setMsg({ kind: 'review', text: 'Uploaded. ⏳ Submitted for review — it appears in the community once approved.' });
        } else {
          setMsg({ kind: 'ok', text: 'Uploaded and shared to the community! 🎉' });
          setTimeout(() => onShared?.(), 1200);
        }
      } catch (e) {
        const reason = parseApiError(e.message);
        setMsg({ kind: 'error', text: `Uploaded to your library, but it can't be shared: ${reason}` });
      }
    } catch (e) {
      setMsg({ kind: 'error', text: parseApiError(e.message) || 'Upload failed.' });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4" onClick={requestClose}>
      <div className="bg-white rounded-xl w-full max-w-lg overflow-hidden flex flex-col" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3 border-b">
          <h3 className="font-semibold text-gray-900 flex items-center gap-2"><Upload className="w-5 h-5 text-orange-500" /> Upload your own</h3>
          <button onClick={requestClose} aria-label="Close" className="text-gray-400 hover:text-gray-700"><X className="w-5 h-5" /></button>
        </div>

        <div className="p-5 space-y-4">
          <p className="text-xs text-gray-500">
            Upload a worksheet you made (PDF, Word, or text), or paste a Google Docs/Slides link.
            {activeClass && <> It’ll be filed under <span className="font-medium text-gray-700">Grade {activeClass.grade_level} {activeClass.subject}</span>.</>}
          </p>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Title <span className="text-gray-400 font-normal">(optional)</span></label>
            <input
              value={title} onChange={e => setTitle(e.target.value)}
              placeholder="e.g. Fractions Review — Set B"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">File</label>
            <input
              type="file"
              accept=".pdf,.doc,.docx,.txt,.md"
              onChange={e => { setFile(e.target.files?.[0] || null); }}
              className="w-full text-sm text-gray-700 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-orange-50 file:text-orange-700 file:text-sm hover:file:bg-orange-100"
            />
            <p className="text-[11px] text-gray-400 mt-1">PDF, Word (.docx), or text. Max 25 MB.</p>
          </div>

          <div className="text-center text-xs text-gray-400">— or —</div>

          <div>
            <label htmlFor={googleUrlId} className="flex items-center gap-1.5 text-sm font-medium text-gray-700 mb-1">
              <GoogleIcon product="docs" size={18} />
              <GoogleIcon product="slides" size={18} />
              Google Docs / Slides link
            </label>
            <input
              id={googleUrlId}
              value={googleUrl} onChange={e => setGoogleUrl(e.target.value)}
              placeholder="https://docs.google.com/presentation/d/…"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
            />
            <p className="text-[11px] text-gray-400 mt-1">Must be viewable by “anyone with the link.” Otherwise export to PDF and upload it.</p>
          </div>

          <label className="flex items-start gap-2 text-sm text-gray-700">
            <input type="checkbox" checked={shareToCommunity} onChange={e => setShareToCommunity(e.target.checked)} className="mt-0.5" />
            <span>Share to the community so other teachers can use it</span>
          </label>

          {shareToCommunity && (
            <label className="flex items-start gap-2 text-sm text-gray-700 bg-orange-50 border border-orange-100 rounded-lg p-3">
              <input type="checkbox" checked={ownsRights} onChange={e => setOwnsRights(e.target.checked)} className="mt-0.5" />
              <span>I created this or have the right to share it, and it contains <strong>no student names or private information</strong>. Shared content is automatically safety-checked.</span>
            </label>
          )}

          {msg && (
            <div className={`text-sm rounded-lg px-3 py-2 border ${
              msg.kind === 'error' ? 'text-red-700 bg-red-50 border-red-200'
              : msg.kind === 'review' ? 'text-amber-700 bg-amber-50 border-amber-200'
              : 'text-green-700 bg-green-50 border-green-200'}`}>
              {msg.text}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 px-5 py-3 border-t bg-gray-50">
          <button onClick={requestClose} className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900">Cancel</button>
          <button
            onClick={submit}
            disabled={busy}
            className="action-primary inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium"
          >
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
            {shareToCommunity ? 'Upload & share' : 'Upload'}
          </button>
        </div>
        {guard}
      </div>
    </div>
  );
}

// apiFetch throws Error("API 400: {json}") — pull the human reason out of it.
export function parseApiError(message) {
  if (!message) return '';
  const i = message.indexOf('{');
  if (i >= 0) {
    try { const o = JSON.parse(message.slice(i)); return o.error || o.message || message; } catch { /* fall through */ }
  }
  return message.replace(/^(API|Upload)\s+\d+:\s*/, '');
}
