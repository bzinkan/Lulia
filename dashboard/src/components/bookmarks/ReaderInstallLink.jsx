'use client';

import { useEffect, useState } from 'react';
import { fetchReaderMode } from '@/lib/readerMode';
import { READER_STORE_URL } from '@/lib/scoreTableImport.mjs';

export default function ReaderInstallLink() {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    let active = true;
    fetchReaderMode().then((mode) => { if (active) setVisible(mode === 'public'); });
    return () => { active = false; };
  }, []);
  if (!visible) return null;
  return (
    <a href={READER_STORE_URL} target="_blank" rel="noreferrer"
      className="inline-block rounded-xl border border-[var(--border)] bg-[var(--cream)] px-3 py-2 text-[13px] font-bold text-[var(--coral)]">
      Install Lulia Reader
    </a>
  );
}
