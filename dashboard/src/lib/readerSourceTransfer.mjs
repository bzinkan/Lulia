import { allowsReaderAction } from './readerActions.mjs';
import { READER_STORE_ID } from './scoreTableImport.mjs';

export const READER_SOURCE_CLAIM = 'claim-reader-source';
const ticket = /^#reader-source=([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/i;
export const readerSourceToken = hash => typeof hash === 'string' ? ticket.exec(hash)?.[1] ?? null : null;

const safe = (s, max) => typeof s === 'string' && s.length <= max
  && !/[\p{Cc}\p{Cf}<>@]|:\/\/|\bwww\.|\b(?:password|token|auth|signature|student[_ -]?id)\s*[:=]/iu.test(s);
const only = (obj, keys) => obj && typeof obj === 'object' && !Array.isArray(obj)
  && Object.keys(obj).every(key => keys.includes(key));

export function cleanReaderSource(value) {
  if (!only(value, ['kind', 'action', 'title', 'attribution', 'blocks', 'ref'])) return null;
  const { kind, action, title, attribution, blocks, ref } = value;
  if (!['article', 'selection', 'pdf', 'lesson'].includes(kind) || !allowsReaderAction(kind, action)
      || !safe(title, 180) || !title.trim() || !safe(attribution, 240) || !Array.isArray(blocks)
      || blocks.length > 200 || (kind === 'pdf' && (blocks.length || attribution))
      || (ref !== undefined && (kind !== 'lesson' || typeof ref !== 'string'
        || !/^[A-Za-z0-9_-]{1,80}\/[A-Fa-f0-9]{32}$/.test(ref)))) return null;
  let last = 0;
  let size = 0;
  const result = { kind, action, title, attribution, blocks: [] };
  for (const block of blocks) {
    if (!only(block, ['id', 'text']) || !Number.isSafeInteger(block.id) || block.id <= last || block.id > 10000
        || typeof block.text !== 'string' || !block.text.trim() || /[\x00-\x08\x0b-\x1f]|[\w.+-]+@[\w.-]+\.\w+|https?:\/\/|\b(?:password|token|student[_ -]?id)\s*[:=]/i.test(block.text)) return null;
    last = block.id;
    size += block.text.length;
    if (size > 20000) return null;
    result.blocks.push({ id: last, text: block.text });
  }
  if (ref) result.ref = ref;
  return result;
}

export function claimReaderSource(runtime, hash) {
  const id = readerSourceToken(hash);
  if (!id || !runtime?.sendMessage) return Promise.resolve(null);
  return new Promise(resolve => {
    const timer = setTimeout(() => resolve(null), 8000);
    try {
      runtime.sendMessage(READER_STORE_ID, { type: READER_SOURCE_CLAIM, id }, incoming => {
        clearTimeout(timer);
        resolve(runtime.lastError ? null : cleanReaderSource(incoming));
      });
    } catch {
      clearTimeout(timer);
      resolve(null);
    }
  });
}
