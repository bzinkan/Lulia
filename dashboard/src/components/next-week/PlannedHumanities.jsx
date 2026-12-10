'use client';

import { useState } from 'react';
import HumanitiesComposer from '@/components/create/HumanitiesComposer';
import { humanitiesActivities } from '@/lib/humanities.mjs';

export default function PlannedHumanities({ days, selections, onChange, grade, subject, busy }) {
  const [chosenDay, setChosenDay] = useState('');
  const day = days.some(d => d.key === chosenDay) ? chosenDay : days[0]?.key;
  if (!day) return null;
  return (
    <fieldset className="mt-4 space-y-2" disabled={busy}>
      <legend className="text-sm font-bold">Reading and writing activities</legend>
      {days.filter(d => selections[d.key]).map(d => <div key={d.key} className="flex gap-2 items-center text-sm">
        <span>{d.label} · {humanitiesActivities[selections[d.key].activity]?.[0]}</span>
        <button type="button" className="underline" onClick={() => {
          const rest = { ...selections }; delete rest[d.key]; onChange(rest);
        }}>Remove<span className="sr-only"> activity for {d.label}</span></button>
      </div>)}
      <label className="block text-sm">Teaching day <select value={day} onChange={e => setChosenDay(e.target.value)}>
        {days.map(d => <option key={d.key} value={d.key}>{d.label}</option>)}
      </select></label>
      <HumanitiesComposer key={day} grade={grade} subject={subject} busy={busy} hideMaps submitLabel="Use on this day"
        onMake={async ({ humanities_activity: activity, source_ids, source_set_id, message }) => {
          onChange({ ...selections, [day]: { day, activity, source_ids: source_ids || [],
            source_set_id: source_set_id || null, prompt: message || '' } });
        }} />
    </fieldset>
  );
}
