import { BookOpen, CalendarDays, Layers3 } from 'lucide-react';
import { lessonCore, extras, supportProfiles } from '@/lib/lessonCollection.mjs';

const formats = [
  ...lessonCore.map((id,i) => [id, ['Warm-up','Teacher guide','Worksheet','Student slides','Exit ticket','Quiz'][i]]),
  ...extras,
];
function toggle(list, value) {
  return list.includes(value) ? list.filter(id => id !== value) : [...list, value];
}

export default function PackagePicker({ draft, change, disabled }) {
  const hasSheet = draft?.formats.includes('worksheet');
  const mode = draft?.mode;
  return <fieldset className="cw-package" disabled={disabled} aria-label="Complete packages">
    <div className="cw-package-bar">
      <strong><Layers3 size={17} aria-hidden /> Complete package</strong>
      {[['lesson',BookOpen,'Lesson'],['unit',CalendarDays,'Unit']].map(([id,Icon,name]) =>
        <button type="button" key={id} aria-pressed={mode === id} aria-label={'Create a complete ' + id}
          onClick={() => change({mode:mode === id ? 'off' : id, days:undefined, date:undefined, quizDay:undefined})}>
          <Icon size={15} aria-hidden /> {name}
        </button>)}
    </div>
    {draft && <>
      <p role="status">Preview and edit your {mode} in Week Plan. Lulia builds the materials after you approve the plan.</p>
      <div className="cw-package-fields">
        <label>First day<input type="date" value={draft.date} onChange={e => change({date:e.target.value})} /></label>
        {mode === 'unit' && <label>Length<select value={draft.days} onChange={e => change({days:Number(e.target.value)})}>
          {![2,3,4,5].includes(draft.days) && <option value={draft.days}>Choose…</option>}
          {[2,3,4,5].map(n => <option key={n} value={n}>{n} days</option>)}
        </select></label>}
        <label>Print style<select value={draft.printLook} onChange={e => change({printLook:e.target.value})}>
          <option value="">Class style</option>
          <option value="illustrated">Illustrated</option><option value="workbook">Workbook</option>
          <option value="academic">Academic</option><option value="ink_saver">Ink saver</option>
        </select></label>
        {mode === 'unit' && draft.formats.includes('quiz_test') &&
          <label>Quiz<select value={draft.quizDay || ''} onChange={e => change({quizDay:e.target.value})}>
            <option value="">Last day</option>
            {['Monday','Tuesday','Wednesday','Thursday','Friday'].map(day =>
              <option key={day} value={day.slice(0,3).toLowerCase()}>{day}</option>)}
          </select></label>}
      </div>
      <details className="cw-package-choices">
        <summary>{draft.formats.length} formats · Plan and private answer keys included</summary>
        <div>{formats.map(([id,label]) => <label key={id}>
          <input type="checkbox" checked={draft.formats.includes(id)}
            onChange={() => change({formats:toggle(draft.formats,id)})} />{label}
        </label>)}</div>
      </details>
      {hasSheet && <label><input type="checkbox" checked={draft.illustrated}
        onChange={e => change({illustrated:e.target.checked})} />Include instructional illustrations on worksheets</label>}
      {hasSheet && <details className="cw-package-choices" key={draft.suggestSupport ? 'requested' : 'optional'}
        open={draft.suggestSupport || undefined}>
        <summary>Adapted worksheets · {draft.profiles.length || 'Choose supports'}</summary>
        <p>{draft.suggestSupport && !draft.profiles.length
          ? 'Choose the supports you want for separate copies. You can also choose them in the preview.'
          : 'Leave student names out of your request.'}</p>
        <div>{Object.entries(supportProfiles).map(([id,label]) =>
          <label key={id}><input type="checkbox" checked={draft.profiles.includes(id)}
            onChange={() => change({profiles:toggle(draft.profiles,id)})} />{label}</label>)}</div>
      </details>}
      {draft.issue && <p role="alert">{draft.issue}</p>}
    </>}
  </fieldset>;
}
