'use client';
// What to make from a standard or an HMH lesson: the kind, the file and the class's level (Phase 132). The same for every
// tab of Curriculum. Make opens Create, which starts at once.
import ExportIcon from '@/components/exports/ExportIcon';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Loader2, Sparkles } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { loadGoogleProviders } from '@/lib/googleIntegrations';
import StudentSupportSelect from '@/components/StudentSupportSelect';
import { LEVELS, canChooseSupport, filesFor, groupsFor, itemFor, levelOf, makeHref } from '@/lib/makeChoices.mjs';
import { PURPOSES, assessmentLabel } from '@/lib/assessmentPlan.mjs';

const LAST = 'lulia.make.last';

function Chip({ on, disabled, title, onClick, product, children }) {
  return (
    <button type="button" role="radio" aria-checked={on} disabled={disabled} title={title} onClick={onClick}
      className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[12.5px] font-bold disabled:opacity-60"
      style={on ? { background: 'var(--action-terracotta)', color: 'white', border: '1px solid var(--action-terracotta)' }
        : { background: 'white', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
      {product && <ExportIcon product={product} size={16} onColor={on} />}
      {children}
    </button>
  );
}

/** `target` is { standard: code } or { lesson: key }. `note` is a line above the button, such as another grade's. */
export default function MakeChoices({ classId, target, note, lessonSupport }) {
  const { classes, refreshClasses } = useClassContext();
  const [driveOn, setDriveOn] = useState(false);
  const [chosen, setChosen] = useState('worksheet');
  const [file, setFile] = useState(null);
  const [studentSupport, setStudentSupport] = useState('');
  const [purpose, setPurpose] = useState('quiz');
  const [level, setLevel] = useState(() => levelOf(classes.find((c) => c.class_id === classId)));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDriveOn(!!providers.drive?.enabled); });
    try { const last = window.localStorage.getItem(LAST); if (itemFor(last)) setChosen(last); } catch { /* private mode */ }
    return () => { live = false; };
  }, []);

  const groups = groupsFor(driveOn);
  const item = groups.flatMap((g) => g.items).find((i) => i.id === chosen) || itemFor('worksheet');
  const files = filesFor(item, driveOn);
  const as = files.find((f) => f.id === file) || files[0];
  const assessment = item.template === 'quiz_test';

  function choose(id) {
    setChosen(id);
    setFile(null);
    try { window.localStorage.setItem(LAST, id); } catch { /* private mode */ }
  }

  // The level is the class's: Create and Next Week read the same one.
  async function pickLevel(next) {
    if (next === level || saving) return;
    const before = level;
    setLevel(next); setSaving(true); setError('');
    try {
      await apiFetch('/api/v1/next-week/class-settings', { method: 'PUT', body: JSON.stringify({ class_id: classId, level: next }) });
      await refreshClasses?.();
    } catch {
      setLevel(before);
      setError('Lulia couldn’t save that level. Try again.');
    } finally {
      setSaving(false);
    }
  }

  const label = 'text-[12px] font-bold mb-1.5';
  return (
    <div>
      <div role="radiogroup" aria-label="What to make" className="space-y-3">
        {groups.map((group) => (
          <div key={group.id}>
            <p className={label} style={{ color: 'var(--text-mid)' }}>{group.label}</p>
            <div className="flex flex-wrap gap-1.5">
              {group.items.map((i) => <Chip key={i.id} product={i.google ? i.id : null} on={i.id === item.id} title={i.hint} onClick={() => choose(i.id)}>{i.label}</Chip>)}
            </div>
          </div>
        ))}
      </div>
      <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-mid)' }}>{item.hint}.</p>

      {assessment && <div className="mt-4" role="radiogroup" aria-label="Assessment purpose">
        <p className={label} style={{ color: 'var(--text-mid)' }}>Purpose</p>
        <div className="flex flex-wrap gap-1.5">
          {PURPOSES.map(p => <Chip key={p.id} on={purpose === p.id} onClick={() => setPurpose(p.id)}>{p.label}</Chip>)}
        </div>
        <p className="text-xs mt-2">Adjust timing, question formats and skills in Create before generating.</p>
      </div>}

      {lessonSupport === undefined && canChooseSupport(item.id) &&
        <StudentSupportSelect value={studentSupport} onChange={setStudentSupport} />}

      {files.length > 1 && (
        <div className="mt-4" role="radiogroup" aria-label="As a">
          <p className={label} style={{ color: 'var(--text-mid)' }}>As a</p>
          <div className="flex flex-wrap gap-1.5">
            {files.map((f) => <Chip key={f.id} product={f.id} on={f.id === as.id} onClick={() => setFile(f.id)}>{f.label}</Chip>)}
          </div>
        </div>
      )}

      {!assessment && <div className="mt-4" role="radiogroup" aria-label="Level">
        <p className={label} style={{ color: 'var(--text-mid)' }}>Level for this class</p>
        <div className="flex flex-wrap items-center gap-1.5">
          {LEVELS.map((l) => <Chip key={l.id} on={l.id === level} disabled={saving} title={l.hint} onClick={() => pickLevel(l.id)}>{l.label}</Chip>)}
          {saving && <Loader2 className="w-4 h-4 animate-spin" aria-label="Saving" style={{ color: 'var(--text-mid)' }} />}
        </div>
        <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>{LEVELS.find((l) => l.id === level).hint}. Kept for this class.</p>
      </div>}

      {note && <p className="text-[12.5px] mt-3 rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>{note}</p>}
      {error && <p role="alert" className="text-[12.5px] mt-3" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}

      <Link href={makeHref(classId, target, item.id, as?.id, lessonSupport ?? studentSupport, assessment ? purpose : undefined)} aria-disabled={saving} onClick={(e) => { if (saving) e.preventDefault(); }}
        className={`action-primary mt-4 w-full py-2.5 rounded-xl font-semibold text-[14px] flex items-center justify-center gap-2 ${saving ? 'opacity-60' : ''}`}>
        <ExportIcon product={as?.id} onColor fallback={<Sparkles className="w-4 h-4" aria-hidden="true" />} />
        {assessment ? `Plan ${assessmentLabel(purpose).toLowerCase()} in Create` : `Make ${item.label.replace(/^(?!Google)./, c => c.toLowerCase())}`}
      </Link>
    </div>
  );
}
