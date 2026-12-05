'use client';

// A week that reaches past the lessons written so far (Phase 164): the year plan's next unit has its lessons written
// before the week is planned, on the teacher's tap. One model call.

import { useState } from 'react';
import Link from 'next/link';
import { Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { dueLine, localToday } from '@/lib/yearPlan.mjs';

export default function YearDue({ classId, due, disabled = false, onWritten }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  if (!due) return null;

  async function write() {
    setBusy(true);
    setProblem('');
    try {
      await apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(due.key)}/lessons`, {
        method: 'POST', body: JSON.stringify({ class_id: classId, today: localToday() }),
      });
      onWritten?.();
    } catch (e) {
      setProblem(plainError(e, 'Lulia couldn’t write those lessons. Try again.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 rounded-xl px-4 py-3 text-[13px]" style={{ background: '#E0EEF0', border: '1px solid #B9D3D7', color: 'var(--text-dark)' }}>
      <p>{dueLine(due)}</p>
      <div className="flex flex-wrap items-center gap-3 mt-2">
        <button type="button" disabled={disabled || busy} onClick={write}
          className="action-primary inline-flex items-center gap-2 px-4 py-1.5 rounded-lg text-[13px] font-bold disabled:opacity-50">
          {busy && <Loader2 className="w-4 h-4 animate-spin" />}
          {busy ? 'Lulia is writing its lessons...' : 'Write its lessons'}
        </button>
        <Link href="/curriculum?view=year" className="font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>See the year</Link>
      </div>
      {problem && <p role="alert" className="mt-2 font-semibold" style={{ color: 'var(--red, #B91C1C)' }}>{problem}</p>}
    </div>
  );
}
