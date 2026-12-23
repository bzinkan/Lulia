'use client';

import { canPromoteReader, useReaderConfig } from '@/lib/readerMode';
import { READER_STORE_URL } from '@/lib/scoreTableImport.mjs';

export function ReaderStoreLink({ config, className, children }) {
  if (!canPromoteReader(config)) return null;
  return <a href={READER_STORE_URL} target="_blank" rel="noreferrer" className={className}>{children}</a>;
}

export default function ReaderInstallLink() {
  const config = useReaderConfig();
  return (
    <ReaderStoreLink config={config}
      className="inline-block rounded-xl border border-[var(--border)] bg-[var(--cream)] px-3 py-2 text-[13px] font-bold text-[var(--coral)]">
      Install Lulia Reader
    </ReaderStoreLink>
  );
}
