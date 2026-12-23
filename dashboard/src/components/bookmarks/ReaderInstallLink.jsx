'use client';

import { canPromoteReader } from '@/lib/readerMode';
import { READER_STORE_URL } from '@/lib/scoreTableImport.mjs';

export function ReaderStoreLink({ config, className, children }) {
  if (!canPromoteReader(config)) return null;
  return <a href={READER_STORE_URL} target="_blank" rel="noreferrer" className={className}>{children}</a>;
}
