'use client';

import { useRef } from 'react';
import { AlertCircle, ImagePlus, Loader2, X } from 'lucide-react';
import { ACCEPT, MAX_PICTURES, NOTE } from '@/lib/chatPictures.mjs';

/** The pictures waiting beside a message, each with a way to take it off. Nothing is drawn when there are none. */
export function PictureTray({ pics, disabled = false }) {
  if (!pics.pictures.length && !pics.problem) return null;
  return (
    <div className="chat-pics" aria-live="polite">
      {pics.pictures.length > 0 && (
        <ul className="chat-pics-row" aria-label="Pictures going with this message">
          {pics.pictures.map((picture, index) => (
            <li key={picture.key} className={`chat-pic chat-pic-${picture.status}`}>
              {/* A local copy of the teacher's own file, so it shows at once. */}
              <img src={picture.url} alt={`Picture ${index + 1}${picture.status === 'failed' ? ', not uploaded' : ''}`} />
              {picture.status === 'uploading' && <span className="chat-pic-state" role="status"><Loader2 size={16} className="animate-spin" aria-hidden="true" /><span className="sr-only">Uploading</span></span>}
              {picture.status === 'failed' && <span className="chat-pic-state"><AlertCircle size={16} aria-hidden="true" /></span>}
              <button type="button" className="chat-pic-remove" disabled={disabled} onClick={() => pics.remove(picture.key)}
                aria-label={`Take picture ${index + 1} off`} title="Take this picture off"><X size={12} aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
      {pics.pictures.length > 0 && <p className="chat-pics-note">{NOTE}</p>}
      {pics.problem && <p className="chat-pics-problem" role="alert">{pics.problem}</p>}
    </div>
  );
}

/** The button that opens the file chooser, for a teacher who would rather not paste. */
export function AttachPicture({ pics, disabled = false, className = '', label = 'Picture' }) {
  const chooser = useRef(null);
  const full = pics.pictures.length >= MAX_PICTURES;
  return (
    <>
      <input ref={chooser} type="file" accept={ACCEPT} multiple hidden tabIndex={-1}
        onChange={(event) => { pics.add(Array.from(event.target.files || [])); event.target.value = ''; }} />
      <button type="button" className={`chat-attach ${className}`.trim()} disabled={disabled || full}
        title={full ? `Up to ${MAX_PICTURES} pictures in one message` : 'Attach a picture of what you want. You can also paste one or drop it here.'}
        onClick={() => chooser.current?.click()}>
        <ImagePlus size={15} aria-hidden="true" /> {label}
      </button>
    </>
  );
}
