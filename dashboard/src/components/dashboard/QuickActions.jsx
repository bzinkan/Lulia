'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useWorksheetLibraryEnabled } from '@/lib/worksheetLibrary';

const actions = [
  { label: 'Next Week',        icon: 'planner.png',   href: '/next-week', accent: 'var(--coral)' },
  { label: 'Upload Materials', icon: 'document.png',  href: '/library',   accent: 'var(--sage)' },
  { label: 'Create',           icon: 'pen.png',       href: '/create',    accent: 'var(--teal)' },
  { label: 'Reteach',          icon: 'lightbulb.png', href: '/reteach',   accent: 'var(--mustard)' },
  // Shown only when the worksheet_library feature flag is on for this teacher.
  { label: 'Worksheets',       icon: 'document.png',  href: '/library/worksheets', accent: 'var(--teal)', flag: 'worksheet_library' },
];

export default function QuickActions() {
  const worksheetLibraryOn = useWorksheetLibraryEnabled();
  const visible = actions.filter(a => !a.flag || (a.flag === 'worksheet_library' && worksheetLibraryOn));
  return (
    <div
      className="rounded-card p-6"
      style={{
        background: 'var(--warm-card)',
        border: '1px solid var(--border)',
        boxShadow: '0 4px 16px var(--shadow)',
      }}
    >
      <h2 className="font-serif text-[20px] mb-4" style={{ color: 'var(--text-dark)' }}>
        Quick Actions
      </h2>
      <div className="grid grid-cols-2 gap-3">
        {visible.map(action => (
          <Link
            key={action.label}
            href={action.href}
            className="hover-lift flex flex-col items-center gap-2 p-4 rounded-xl text-center"
            style={{
              background: 'var(--cream)',
              border: '1px solid var(--border)',
            }}
          >
            <div
              className="w-11 h-11 rounded-xl flex items-center justify-center"
              style={{ background: `${action.accent}15` }}
            >
              <Image src={`/icons/${action.icon}`} alt="" width={28} height={28} style={{ opacity: 0.85 }} />
            </div>
            <span className="text-[12px] font-bold" style={{ color: 'var(--text-dark)' }}>
              {action.label}
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}
