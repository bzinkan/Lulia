import { gradeTitle } from './classNames.mjs';
import { READER_VIDEO_FORMATS } from './readerVideoTransfer.mjs';

const choices = new Set([...READER_VIDEO_FORMATS, 'approve', 'partial', 'retry', 'cancel']);
const requestId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

/** Only canonical watch pages are safe to open from history, a draft or a Reader preview. */
export function videoHost(url) {
  if (typeof url !== 'string') return null;
  if (/^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}$/.test(url)) return 'YouTube';
  if (/^https:\/\/svs\.gsfc\.nasa\.gov\/[1-9]\d{3,5}\/$/.test(url)) return 'NASA';
  return null;
}

/** The checked source and any approval stay on the server. */
export function videoTurn(button) {
  if (button?.type !== 'from_video') return null;
  const { video_id, video_choice, video_request_id } = button;
  if (!choices.has(video_choice) || typeof video_id !== 'string' || !/^(?:[\w-]{11}|nasa:[1-9]\d{3,5})$/.test(video_id)
      || !requestId.test(video_request_id)) return null;
  return { action: 'from_video', video_id, video_choice, video_request_id };
}

/** Earlier replies are history. A later choice can replace an approval or cancel it entirely. */
export function videoReply(message, enabled, latest) {
  const url = message.video?.url;
  const preview = enabled && videoHost(url) ? url : null;
  const actions = (message.actions || []).filter(button =>
    button.type !== 'from_video' || (enabled && latest && videoTurn(button)));
  return { preview, actions };
}

/** A local status for Send. The server decides whether it can read the link. */
export function videoProgress(body, grade) {
  if (!grade) return '';
  const retry = body.action === 'from_video' && body.video_choice === 'retry';
  const linked = /https:\/\/(?:(?:www\.|m\.)?youtube\.com\/watch\?|youtu\.be\/|svs\.gsfc\.nasa\.gov\/[1-9]\d{3,5}\/)/i.test(body.message);
  return retry || linked ? `Checking that video for ${gradeTitle(grade).toLowerCase()}…` : '';
}
