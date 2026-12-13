'use client';

// A quiz the teacher already has in a file, read into this thread so it can be a Google Form (Phase 162).
import GoogleIcon from '@/components/GoogleIcon';
import { useState } from 'react';
import { createPortal } from 'react-dom';
import { FileUp, Loader2, X } from 'lucide-react';
import { apiUpload } from '@/lib/api';
import { useCloseGuard } from '@/components/CloseGuard';
import { hasEntries } from '@/lib/closeGuard.mjs';
import { plainError } from '@/lib/plainError.mjs';
import { ACCEPT, COULD_NOT_READ, MAX_MB, fileProblem, namesOf } from '@/lib/fileQuiz.mjs';

/**
 * `onTurn(result, names)` takes the turn the server answers with: the quiz it read, or Lulia's plain
 * reply when it could not. `googleOn` says whether a Google Form can be made here.
 */
export default function FileQuizUpload({ threadId, classId, googleOn = true, onClose, onTurn }) {
  const [files, setFiles] = useState([]);
  const [keyFiles, setKeyFiles] = useState([]);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState(null);

  async function read() {
    const wrong = fileProblem(files, keyFiles);
    if (wrong) { setError(wrong); return; }
    setReading(true); setError(null);
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    keyFiles.forEach((f) => fd.append('key_files', f));
    if (threadId) fd.append('thread_id', threadId);
    else if (classId) fd.append('class_id', classId);
    try {
      const result = await apiUpload('/api/v1/create/turns/file', fd);
      onTurn?.(result, namesOf(files));
      onClose();
    } catch (e) {
      setError(plainError(e, COULD_NOT_READ));
      setReading(false);
    }
  }

  const { requestClose, guard } = useCloseGuard(hasEntries({ files, keyFiles }), onClose, { what: 'the files you chose' });
  const close = () => { if (!reading) requestClose(); };
  if (typeof document === 'undefined') return null;
  return createPortal(
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[70]" onClick={close}>
      <div className="rounded-card w-full max-w-xl mx-4 max-h-[92vh] overflow-y-auto p-5"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Make a Google Form from a file">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <h3 className="flex items-center gap-2 font-serif text-[21px] leading-tight" style={{ color: 'var(--text-dark)' }}>
              {googleOn && <GoogleIcon product="forms" size={22} />}
              {googleOn ? 'Make a Google Form from a file' : 'Bring in a quiz from a file'}
            </h3>
            <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
              A quiz or worksheet you already have. Lulia copies its questions as they are printed
              {googleOn ? ', and from there it is one press to a Google Form that marks itself.' : ', and you can change, print or save it from there.'}
            </p>
          </div>
          <button type="button" onClick={close} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>

        <div className="grid gap-3">
          <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
            The quiz
            <span className="block text-[11.5px] font-normal" style={{ color: 'var(--text-light)' }}>
              A PDF, a Word file (.docx), or a photo of each page in order. A blank copy, not a student&rsquo;s. Up to 10 pages and {MAX_MB} MB.
            </span>
            <input type="file" accept={ACCEPT} multiple disabled={reading} className="mt-1 text-[12.5px]" aria-label="The quiz file"
              onChange={(e) => { setFiles([...e.target.files]); setError(null); }} />
          </label>
          <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
            Its answer key <span className="font-normal" style={{ color: 'var(--text-light)' }}>(only if it is a separate file)</span>
            <span className="block text-[11.5px] font-normal" style={{ color: 'var(--text-light)' }}>
              A key inside the quiz file is found by itself. With no key, Lulia works out the answers and you check them.
            </span>
            <input type="file" accept={ACCEPT} multiple disabled={reading} className="mt-1 text-[12.5px]" aria-label="The answer key file"
              onChange={(e) => { setKeyFiles([...e.target.files]); setError(null); }} />
          </label>
          {error && <p role="alert" className="text-[12.5px]" style={{ color: 'var(--red)' }}>{error}</p>}
          <div className="flex items-center gap-3">
            <button type="button" disabled={reading} onClick={read} className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
              {reading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />}
              {reading ? 'Reading the file…' : 'Read the file'}
            </button>
            {reading && <span role="status" className="text-[12px]" style={{ color: 'var(--text-mid)' }}>Lulia is copying the questions and checking the answers. Usually under a minute.</span>}
          </div>
          <p className="text-[11.5px] rounded-[10px] px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
            The quiz stays private to you. It is never shared with other teachers, and you check it before students see it.
          </p>
        </div>
        {guard}
      </div>
    </div>,
    document.body,
  );
}
