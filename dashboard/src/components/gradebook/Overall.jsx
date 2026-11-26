'use client';
import { overallTone } from '@/lib/gradebook.mjs';

const TONES = {
  hi: { background: '#E3EFE9', color: '#3E6E5B' },
  mid: { background: '#F4ECDD', color: 'var(--text-dark)' },
  lo: { background: '#F8E1DA', color: '#C2412D' },
  none: { background: 'transparent', color: 'var(--text-light)' },
};

/** A student's overall percent as a chip: green from 90, red under 70. */
export default function Overall({ value }) {
  return (
    <span className="inline-block min-w-[54px] text-center text-[13px] font-extrabold px-2 py-[3px] rounded-full"
      style={TONES[overallTone(value == null ? null : Math.round(value))]}>
      {value == null ? '–' : `${Math.round(value)}%`}
    </span>
  );
}
