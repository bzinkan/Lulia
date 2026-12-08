'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, apiUpload } from '@/lib/api';
import { carriesFiles, kindOf, picturesFrom, readyIds, stillUploading, takeFiles, uploadProblem } from '@/lib/chatPictures.mjs';

let serial = 0;

/**
 * The pictures and files waiting beside a message (Phase 144; a PDF or a Word file since Phase 185). A pasted, dropped
 * or attached one is uploaded at once and shown as a small tile; its id goes with the message when it is sent. Lulia
 * reads it then, not before, so one taken off again costs nothing.
 *
 * `take()` hands the waiting pictures to a send and empties the tray; `done(taken)` lets them go once the message
 * went through, and `putBack(taken)` returns them when it did not.
 */
export default function useChatPictures({ disabled = false } = {}) {
  const [pictures, setPictures] = useState([]);
  const [problem, setProblem] = useState(null);
  const [dropping, setDropping] = useState(false);
  const live = useRef(true);
  const held = useRef([]);            // the newest list, for the cleanup when the page is left
  held.current = pictures;

  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
      for (const picture of held.current) {
        URL.revokeObjectURL(picture.url);
        if (picture.id) forget(picture.id);          // never sent: nothing needs it
      }
    };
  }, []);

  const add = useCallback((chosen) => {
    if (disabled) return;
    const { take, problem: why } = takeFiles(chosen, held.current.length);
    setProblem(why);
    if (!take.length) return;
    const fresh = take.map(file => ({ key: `p${++serial}`, name: file.name || 'picture', kind: kindOf(file), pages: 0,
      url: URL.createObjectURL(file), status: 'uploading', id: null }));
    setPictures(prev => [...prev, ...fresh]);
    take.forEach((file, index) => {
      const key = fresh[index].key;
      const form = new FormData();
      form.append('file', file, file.name || 'picture.png');
      apiUpload('/api/v1/chat-pictures', form)
        .then((kept) => {
          if (!live.current || !held.current.some(p => p.key === key)) { forget(kept.picture_id); return; }   // taken off meanwhile
          setPictures(prev => prev.map(p => (p.key === key ? { ...p, status: 'ready', id: kept.picture_id, pages: kept.pages || 0 } : p)));
        })
        .catch((error) => {
          if (!live.current) return;
          setPictures(prev => prev.map(p => (p.key === key ? { ...p, status: 'failed' } : p)));
          setProblem(uploadProblem(error));
        });
    });
  }, [disabled]);

  const remove = useCallback((key) => {
    // Tidying up happens here, once, and never inside the state update: React may run that twice.
    const picture = held.current.find(p => p.key === key);
    if (picture) {
      URL.revokeObjectURL(picture.url);
      if (picture.id) forget(picture.id);
    }
    setPictures(prev => prev.filter(p => p.key !== key));
    setProblem(null);
  }, []);

  const take = useCallback(() => {
    const taken = held.current.filter(p => p.status === 'ready' && p.id);
    setPictures(prev => prev.filter(p => !taken.includes(p)));
    setProblem(null);
    return { ids: taken.map(p => p.id), pictures: taken };
  }, []);

  const done = useCallback((taken) => {
    for (const picture of taken?.pictures || []) URL.revokeObjectURL(picture.url);
  }, []);

  const putBack = useCallback((taken) => {
    if (!live.current || !taken?.pictures?.length) return;
    setPictures(prev => [...taken.pictures, ...prev]);
  }, []);

  /** Empties the tray without sending: a new thread, another class. */
  const clear = useCallback(() => {
    for (const picture of held.current) {
      URL.revokeObjectURL(picture.url);
      if (picture.id) forget(picture.id);
    }
    setPictures([]);
    setProblem(null);
  }, []);

  // What the box that takes the pictures spreads on itself.
  const onPaste = useCallback((event) => {
    const files = picturesFrom(event.clipboardData, { paste: true });
    if (!files.length) return;
    event.preventDefault();             // the picture, not its file name, goes in
    add(files);
  }, [add]);
  const onDragOver = useCallback((event) => {
    if (disabled || !carriesFiles(event.dataTransfer)) return;
    event.preventDefault();
    setDropping(true);
  }, [disabled]);
  const onDragLeave = useCallback((event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setDropping(false);
  }, []);
  const onDrop = useCallback((event) => {
    setDropping(false);
    if (disabled || !carriesFiles(event.dataTransfer)) return;
    event.preventDefault();
    add(Array.from(event.dataTransfer.files || []));
  }, [add, disabled]);

  return {
    pictures, problem, dropping, add, remove, take, done, putBack, clear,
    ids: readyIds(pictures), uploading: stillUploading(pictures),
    paste: { onPaste }, drop: { onDragOver, onDragLeave, onDrop },
  };
}

function forget(id) {
  apiFetch(`/api/v1/chat-pictures/${id}`, { method: 'DELETE' }).catch(() => { /* it is only tidying up */ });
}
