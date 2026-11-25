'use client';
import Image from 'next/image';
import Link from 'next/link';
import AccountMenu from './AccountMenu';

// Slim top bar for Home mode (the environment picker + global routes). No feature
// sidebar — just the wordmark (→ picker) and the global account menu.
export default function HomeTopBar() {
  return (
    <header
      className="fixed top-0 left-0 right-0 h-16 flex items-center justify-between px-5 z-30"
      style={{ background: 'var(--warm-card)', borderBottom: '1px solid var(--border)' }}
    >
      <Link href="/environments" className="flex items-center gap-2">
        <Image src="/icon.svg" alt="" width={36} height={36} />
        <span className="font-serif text-lg" style={{ color: 'var(--text-dark)' }}>Lulia</span>
      </Link>
      <AccountMenu variant="topbar" />
    </header>
  );
}
