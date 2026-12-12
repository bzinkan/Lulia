'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useWorksheetLibraryEnabled } from '@/lib/worksheetLibrary';

import styles from './Fieldnotes.module.css';

const actions = [
  { label: 'Next Week',        icon: 'planner.png',   href: '/next-week' },
  { label: 'Upload Materials', icon: 'document.png',  href: '/library',   accent: 'var(--sage)' },
  { label: 'Create',           icon: 'pen.png',       href: '/create',    accent: 'var(--teal)' },
  // Shown only when the worksheet_library feature flag is on for this teacher.
  { label: 'Worksheets',       icon: 'document.png',  href: '/library/worksheets', flag: 'worksheet_library' },
];

export default function QuickActions() {
  const worksheetLibraryOn = useWorksheetLibraryEnabled();
  const visible = actions.filter(a => !a.flag || (a.flag === 'worksheet_library' && worksheetLibraryOn));
  return (
    <section className={styles.quick}>
      <h2>Quick actions</h2>
      <div className={styles.quickLinks}>
        {visible.map(action => (
          <Link key={action.label} href={action.href}>
            <Image src={`/icons/${action.icon}`} alt="" width={32} height={32} />
            {action.label}
          </Link>
        ))}
      </div>
    </section>
  );
}
