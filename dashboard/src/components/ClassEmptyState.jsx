'use client';
import Image from 'next/image';
import { Plus } from 'lucide-react';

// Shown when a teacher has no environments yet. Lives on the picker (/environments).
export default function ClassEmptyState({ onCreate }) {
  return (
    <div style={{
      background: 'var(--warm-card)', borderRadius: 16, border: '1px solid var(--border)',
      padding: '48px 24px', textAlign: 'center', maxWidth: 560, margin: '0 auto',
    }}>
      <Image src="/icons/graduation.png" alt="" width={56} height={56} style={{ margin: '0 auto 12px' }} />
      <h2 className="font-serif" style={{ fontSize: 20, color: 'var(--text-dark)', marginBottom: 6 }}>
        Welcome to Lulia Class Plan
      </h2>
      <p style={{ fontSize: 14, color: 'var(--text-mid)', maxWidth: 460, margin: '0 auto 20px', lineHeight: 1.5 }}>
        Create your first environment to get started. Each grade/subject keeps its own standards,
        curriculum, and materials separate so Lulia&apos;s AI stays focused on the right grade and subject.
      </p>
      <button onClick={onCreate} style={{
        padding: '11px 26px', borderRadius: 10, border: 'none', background: 'var(--coral)',
        color: 'white', cursor: 'pointer', fontSize: 14, fontWeight: 600,
        display: 'inline-flex', alignItems: 'center', gap: 8,
      }}>
        <Plus style={{ width: 16, height: 16 }} /> Create your first environment
      </button>
    </div>
  );
}
