import { READER_STORE_ID } from './scoreTableImport.mjs';
import { videoHost } from './createVideo.mjs';
import { READER_VIDEO_CLAIM, READER_VIDEO_FORMATS, cleanReaderVideo, readerVideoToken } from './readerVideoTransfer.mjs';

/** A one-use handoff stays in memory. The extension may be missing or the selection expired. */
export function claimReaderVideo(runtime, hash) {
  const id = readerVideoToken(hash);
  if (!id || !runtime?.sendMessage) return Promise.resolve(null);
  return new Promise(resolve => {
    const timer = setTimeout(() => resolve(null), 8000);
    try {
      runtime.sendMessage(READER_STORE_ID, { type: READER_VIDEO_CLAIM, id }, incoming => {
        clearTimeout(timer);
        resolve(runtime.lastError ? null : cleanReaderVideo(incoming));
      });
    } catch {
      clearTimeout(timer);
      resolve(null);
    }
  });
}

const youtube = id => typeof id === 'string' && /^[\w-]{11}$/.test(id)
  ? 'https://www.youtube.com/watch?v=' + id : null;

export function readerVideoUrl(video) {
  if (video.kind === 'youtube') return youtube(video.videoId);
  if (video.kind === 'nasa' && typeof video.nasaId === 'string' && /^[1-9]\d{3,5}$/.test(video.nasaId)) {
    return 'https://svs.gsfc.nasa.gov/' + video.nasaId + '/';
  }
  return null;
}

/** Check the edited title again and keep the query separate from the teacher's notes. */
export function readerMatchRequest(video, title, classId) {
  const edited = cleanReaderVideo({ ...video, title });
  if (edited?.kind !== 'lookup' || !edited.title || !classId) return null;
  return { title: edited.title, publisher: edited.publisher, class_id: classId };
}

/** Search results are suggestions, never a selection. Construct every link locally. */
export function readerMatches(matches) {
  if (!Array.isArray(matches)) return [];
  const found = new Map();
  for (const match of matches) {
    const url = youtube(match?.video_id);
    if (url && typeof match.title === 'string' && match.title.trim() && !found.has(url)) {
      found.set(url, { url, title: match.title, creator: typeof match.creator === 'string' ? match.creator : '' });
    }
  }
  return [...found.values()];
}

// A second link would make the source ambiguous or turn original work into a video request.
export const containsLink = text => /(?:[a-z][a-z0-9+.-]*:\/\/|www\.|youtube\.com\/|youtu\.be\/|svs\.gsfc\.nasa\.gov\/)/i.test(text);

export const quizTypes = [
  { id: 'multiple_choice', label: 'Multiple choice' },
  { id: 'short_answer', label: 'Short answer' },
  { id: 'true_false', label: 'True or false' },
];

/** Only the chosen source, format and teacher's own words belong in a Create turn. */
export function readerTurn({ video, format, notes, ownTopic, matches = [], selected, count = '', questionType = '' }) {
  const text = notes.trim();
  if (!READER_VIDEO_FORMATS.includes(format) || containsLink(text)) return null;
  if (video.kind === 'topic' || ownTopic) {
    return text ? { template_id: format, message: text } : null;
  }
  const url = video.kind === 'lookup'
    ? matches.find(candidate => candidate.url === selected)?.url : readerVideoUrl(video);
  if (!videoHost(url)) return null;
  const turn = { template_id: format, message: text ? url + ' about ' + text : url };
  if (count !== '') {
    if (!/^[1-9]\d?$/.test(count) || Number(count) > (format === 'slide_deck' ? 12 : 50)) return null;
    turn.question_count = Number(count);
  }
  if (format === 'quiz_test' && questionType) {
    if (!quizTypes.some(item => item.id === questionType)) return null;
    turn.video_question_type = questionType;
  }
  return turn;
}
