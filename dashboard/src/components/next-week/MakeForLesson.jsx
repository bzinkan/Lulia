'use client';
// Make something for one day's lesson, from that day's window on Next Week or the Calendar (Phase 160). Brian opened a
// day whose worksheet and exit ticket HMH covers and found a plan with nothing to make. Each button opens Create, which
// makes it at once from the lesson on screen and puts it on the Calendar for that day; More is Curriculum's Make window.
import GoogleIcon from '@/components/GoogleIcon';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ChevronDown, ChevronUp, Sparkles } from 'lucide-react';
import StudentSupportSelect from '@/components/StudentSupportSelect';
import MakeChoices from '@/components/curriculum/MakeChoices';
import { loadGoogleProviders } from '@/lib/googleIntegrations';
import { makeHref, quickMakes } from '@/lib/makeChoices.mjs';

/** `target` is a day's lesson ({ day, plan }, `dayTarget`); `dayName` is "Friday". Shows nothing without a class or a day. */
export default function MakeForLesson({ classId, target, dayName, className = '' }) {
  const [driveOn, setDriveOn] = useState(false);
  const [more, setMore] = useState(false);
  const [studentSupport, setStudentSupport] = useState('');

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDriveOn(!!providers.drive?.enabled); });
    return () => { live = false; };
  }, []);

  if (!classId || !target?.day) return null;
  const button = 'inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold';
  return (
    <section aria-label="Make something for this lesson" className={`rounded-xl px-3 py-2.5 ${className}`}
      style={{ background: 'white', border: '1px solid var(--border)' }}>
      <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--teal, #4E8C96)' }}>Make something for this lesson</p>
      <StudentSupportSelect value={studentSupport} onChange={setStudentSupport} />
      <div className="flex flex-wrap gap-2 mt-2">
        {quickMakes(driveOn).map((make) => (
          <Link key={make.id} href={makeHref(classId, target, make.id, make.file, studentSupport)} className={button}
            style={{ background: 'white', color: 'var(--coral)', border: '1px solid var(--coral)' }}>
            {make.file === 'slides' ? <GoogleIcon product="slides" /> : <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />}
            {make.label}
          </Link>
        ))}
        <button type="button" aria-expanded={more} onClick={() => setMore((open) => !open)} className={button}
          style={{ background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
          More {more ? <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />}
        </button>
      </div>
      <p className="text-[12px] mt-2" style={{ color: 'var(--text-light)' }}>
        Lulia makes it from this lesson and puts it on your Calendar{dayName ? ` for ${dayName}` : ' that day'}. It opens in Create.
      </p>
      {more && (
        <div className="mt-3 pt-3" style={{ borderTop: '1px solid var(--border)' }}>
          <MakeChoices classId={classId} target={target} lessonSupport={studentSupport} />
        </div>
      )}
    </section>
  );
}
