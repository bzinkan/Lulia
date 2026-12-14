'use client';

import { useEffect, useRef, useState } from 'react';
import { ExternalLink, Loader2, Search } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { friendlyError, gradeLabel } from '@/lib/worksheetLibrary';
import { videoHost } from '@/lib/createVideo.mjs';
import { containsLink, quizTypes, readerMatches, readerMatchRequest, readerTurn, readerVideoUrl } from '@/lib/readerVideoReview.mjs';
import MaterialIcon from './MaterialIcon';

const messages = {
  waiting: 'Getting your selection from Lulia Reader…',
  expired: 'This selection is no longer available. Open the video and click Lulia Reader again.',
  off: 'Creating from a video is unavailable right now. You can still create from your own topic.',
};
const formats = [
  { id: 'worksheet', label: 'Worksheet', icon: 'worksheet' },
  { id: 'slide_deck', label: 'Teaching slides', icon: 'slides' },
  { id: 'quiz_test', label: 'Quiz', icon: 'quiz_test' },
];
const field = 'mt-1 block w-full rounded-xl border border-[var(--control-border)] bg-[var(--warm-card)] px-3 py-2 text-sm font-normal';

function Preview({ url, title }) {
  return <a href={url} target="_blank" rel="noopener noreferrer" className="cw-link inline-flex items-center gap-1">
    Watch on {videoHost(url)}<span className="sr-only"> · {title}</span><ExternalLink size={13} aria-hidden="true" />
  </a>;
}

export default function ReaderVideoReview({ status, onDismiss, ...props }) {
  return <section className="cw-panel cw-chat space-y-4 text-sm" aria-label="Lulia Reader">
    {status === 'ready' ? <ReviewForm {...props} onDismiss={onDismiss} /> : <>
      <h1>Lulia Reader</h1>
      <p role="status">{messages[status]}</p>
      <button type="button" className="cw-button" onClick={onDismiss}>Back to Create</button>
    </>}
  </section>;
}

function ReviewForm({ video, activeClass, busy, progress, error, Cost, onDismiss, onCreate }) {
  const [format, setFormat] = useState(video.format);
  const [count, setCount] = useState('');
  const [questionType, setQuestionType] = useState('');
  const maxCount = format === 'slide_deck' ? 12 : 50;
  const [notes, setNotes] = useState('');
  const [ownTopic, setOwnTopic] = useState(video.kind === 'topic');
  const [title, setTitle] = useState(video.title || '');
  const [result, setResult] = useState(null);
  const [selected, setSelected] = useState(null);
  const [searching, setSearching] = useState(false);
  const search = useRef(null);
  const source = readerVideoUrl(video);
  const lookup = video.kind === 'lookup' && !ownTopic;
  const classId = activeClass?.class_id;
  const query = lookup && readerMatchRequest(video, title, classId);
  const matches = result?.matches || [];
  const turn = readerTurn({ video, format, notes, ownTopic, matches, selected, count, questionType });
  const label = formats.find(item => item.id === format).label;

  // Create mounts a new review on a class change. Never present results from a previous class.
  useEffect(() => () => search.current?.abort(), []);

  async function findVideo(event) {
    event.preventDefault();
    if (!query || busy || search.current) return;
    const controller = new AbortController();
    search.current = controller;
    setSearching(true);
    setSelected(null);
    setResult(null);
    try {
      const response = await apiFetch('/api/v1/create/video-matches', {
        method: 'POST', signal: controller.signal, body: JSON.stringify(query),
      });
      if (!controller.signal.aborted) {
        const candidates = readerMatches(response.matches);
        setResult({ matches: candidates, message: response.message ||
          (candidates.length ? 'Preview the videos and choose the one you meant.' : 'No matching videos found.') });
      }
    } catch (err) {
      if (!controller.signal.aborted) setResult({ message: friendlyError(err, 'Lulia couldn’t search YouTube. Please try again.') });
    } finally {
      search.current = null;
      if (!controller.signal.aborted) setSearching(false);
    }
  }

  return <>
    <h1><MaterialIcon kind="slides" />{ownTopic ? 'Create from your notes' : lookup ? 'Find the same video' : 'Create from this video'}</h1>
    <p className="cw-intro">{classId
      ? ['Lulia Reader', activeClass.name, gradeLabel(activeClass.grade_level)].filter(Boolean).join(' · ')
      : ownTopic ? 'You can add a class above or start with your topic.' : 'Choose or add a class above so Lulia can use its grade.'}</p>
    {source && !ownTopic && <div className="rounded-xl border border-[var(--border)] bg-[var(--cream)] p-3 break-words">
      <h2 className="font-bold">{video.title || 'Selected video'}</h2>
      {video.publisher && <p className="mb-1 text-[var(--text-mid)]">{video.publisher}</p>}
      <Preview url={source} title={video.title} />
    </div>}
    {lookup && <form className="space-y-3" onSubmit={findVideo}>
      <p>{video.title ? 'Check the title before searching for a public YouTube copy.' : 'Enter the video title to look for a public YouTube copy.'} Searching uses one video check.</p>
      <label className="block font-bold">Video title
        <input className={field} required maxLength={180} autoComplete="off" value={title} disabled={busy || searching}
          onChange={event => { setTitle(event.target.value); setResult(null); setSelected(null); }} />
      </label>
      {classId && title.trim() && !query && <p role="alert">Enter a public title without links or private information.</p>}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>Publisher · {video.publisher}</span>
        <button type="submit" className="cw-button" disabled={busy || searching || !query}>
          <Search size={15} aria-hidden="true" />Find on YouTube
        </button>
      </div>
      <p role="status">{searching ? 'Searching YouTube…' : result?.message}</p>
      {!!matches.length && <fieldset className="space-y-2" disabled={busy}>
        <legend className="font-bold">Which one matches?</legend>
        {matches.map(match => <div key={match.url} className="rounded-xl border border-[var(--border)] p-3">
          <label className="flex cursor-pointer items-start gap-2">
            <input type="radio" className="mt-1 accent-[var(--action-terracotta)]" name="reader-match"
              checked={selected === match.url} onChange={() => setSelected(match.url)} />
            <span className="min-w-0 break-words"><strong>{match.title}</strong>
              <span className="block text-[var(--text-mid)]">{match.creator}</span>
            </span>
          </label>
          <div className="ml-5"><Preview url={match.url} title={match.title} /></div>
        </div>)}
      </fieldset>}
    </form>}
    {video.kind !== 'topic' && <button type="button" className="cw-link" disabled={busy || searching}
      onClick={() => { setOwnTopic(!ownTopic); setNotes(''); setSelected(null); }}>
      {ownTopic ? (source ? 'Back to the video' : 'Back to video search') : 'Use my own notes instead'}
    </button>}
    {ownTopic && <p className="rounded-xl bg-[var(--cream)] p-3">
      {video.kind === 'topic' && 'Lulia can’t analyze this publisher’s video. '}
      Describe the lesson in your own words. Lulia will use your topic to find or make material. It won’t analyze the video.
    </p>}
    {(!lookup || selected) && <form className="space-y-4" onSubmit={event => {
      event.preventDefault();
      if (turn && (classId || ownTopic) && !busy && !searching) onCreate(turn);
    }}>
      <fieldset className="cw-slide-kinds" disabled={busy}>
        <legend>What to make</legend>
        <div>{formats.map(item => <label key={item.id} className={item.id === 'quiz_test' ? 'col-span-full' : undefined}>
          <input type="radio" name="reader-format" checked={format === item.id} onChange={() => setFormat(item.id)} />
          <MaterialIcon kind={item.icon} size={20} /><strong>{item.label}</strong>
        </label>)}</div>
      </fieldset>
      {!ownTopic && <div className="flex flex-wrap gap-3">
        <label className="block font-bold">Questions (1 to {maxCount})
          <input type="number" min={1} max={maxCount} step={1} disabled={busy} className={field}
            placeholder="Let Lulia choose" value={count} onChange={event => setCount(event.target.value)} />
        </label>
        {format === 'quiz_test' && <label className="block font-bold">Question type
          <select disabled={busy} className={field} value={questionType} onChange={event => setQuestionType(event.target.value)}>
            <option value="">Mixed</option>
            {quizTypes.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>}
        {count && (!/^[1-9]\d?$/.test(count) || Number(count) > maxCount) &&
          <p role="alert">Enter a whole number between 1 and {maxCount}.</p>}
      </div>}
      <label className="block font-bold">{ownTopic ? 'Your topic or notes' : 'Topic to focus on (optional)'}
        <textarea className={field} value={notes} onChange={event => setNotes(event.target.value)} disabled={busy}
          required={ownTopic} rows={ownTopic ? 4 : 2} autoComplete="off" placeholder={ownTopic
            ? 'What should your class learn or practice?' : 'Leave blank to cover the whole video'} />
      </label>
      {containsLink(notes) && <p role="alert">Enter your own words without links.</p>}
      <Cost template={format} label={label} />
      {error && <p role="alert">{error}</p>}
      {busy && <p role="status">{progress || 'Sending your request…'}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="cw-link" disabled={busy} onClick={onDismiss}>Cancel</button>
        <button type="submit" className="action-primary cw-submit" disabled={busy || (!classId && !ownTopic) || !turn}>
          {busy && <Loader2 size={15} className="animate-spin" aria-hidden="true" />}Make {label.toLowerCase()}
        </button>
      </div>
    </form>}
  </>;
}
