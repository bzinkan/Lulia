'use client';

import { useEffect, useState } from 'react';
import { ImageOff } from 'lucide-react';
import { API_BASE, getAuthToken } from '@/lib/api';

// A picture belongs to its teacher, so it is fetched with the teacher's sign-in and shown from memory; an <img> tag
// alone could not ask for it. Thumbnails are kept for the visit, so a thread that redraws does not fetch them again.
const kept = new Map();

async function fetchPicture(id, size) {
  const token = getAuthToken();
  const res = await fetch(`${API_BASE}/api/v1/chat-pictures/${id}?size=${size}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) {
    const error = new Error(`picture ${res.status}`);
    error.gone = res.status === 404;               // not kept any more; anything else is a load that failed
    throw error;
  }
  return URL.createObjectURL(await res.blob());
}

function thumbnail(id) {
  if (!kept.has(id)) {
    const loading = fetchPicture(id, 'thumb');
    kept.set(id, loading);
    loading.catch(() => kept.delete(id));
  }
  return kept.get(id);
}

/** One picture a teacher sent with a message. A click opens it full size in a new tab. */
export default function ChatPicture({ id, number = 1 }) {
  const [url, setUrl] = useState(null);
  const [gone, setGone] = useState(false);
  const [failed, setFailed] = useState(false);     // a load that failed is not "no longer kept" (Phase 141)
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let live = true;
    setUrl(null); setGone(false); setFailed(false);
    thumbnail(id).then((made) => { if (live) setUrl(made); })
      .catch((error) => { if (live) (error?.gone ? setGone : setFailed)(true); });
    return () => { live = false; };
  }, [id, tries]);

  async function open() {
    const tab = window.open('', '_blank');           // opened in the click itself, so the browser allows it
    try {
      const full = await fetchPicture(id, 'full');
      if (tab) tab.location.href = full;
      setTimeout(() => URL.revokeObjectURL(full), 60000);
    } catch (error) {
      tab?.close();
      if (error?.gone) setGone(true);              // else the small picture stays, and another click tries again
    }
  }

  if (gone) {
    return <span className="chat-sent-pic chat-sent-gone" title="This picture is no longer kept"><ImageOff size={16} aria-hidden="true" /><span className="sr-only">Picture {number}, no longer kept</span></span>;
  }
  if (failed) {
    return (
      <button type="button" className="chat-sent-pic chat-sent-gone" onClick={() => setTries(n => n + 1)} title="This picture didn’t load. Click to try again.">
        <ImageOff size={16} aria-hidden="true" /><span className="sr-only">Picture {number} didn’t load. Try again.</span>
      </button>
    );
  }
  return (
    <button type="button" className="chat-sent-pic" onClick={open} disabled={!url} title="Open the picture">
      {url ? <img src={url} alt={`Picture ${number} sent with this message`} /> : <span className="chat-sent-wait" aria-hidden="true" />}
      {!url && <span className="sr-only">Picture {number}, loading</span>}
    </button>
  );
}

/** The pictures of one message, in a row. */
export function ChatPictures({ ids }) {
  if (!Array.isArray(ids) || !ids.length) return null;
  return <span className="chat-sent-pics">{ids.map((id, index) => <ChatPicture key={id} id={id} number={index + 1} />)}</span>;
}
