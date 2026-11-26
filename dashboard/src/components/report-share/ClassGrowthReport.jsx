'use client';

import {compareGoal, periodLabel} from './growthFollowup.mjs';

const skillLimit = 5;
const rowLabel = student => student.student_name || 'Former class member';
const countWith = (n, singular, plural = singular + 's') => n + ' ' + (n === 1 ? singular : plural);

function SkillSummary({skills, target}) {
  const needs = skills.filter(s => s.below > 0)
    .sort((a,b) => b.below - a.below || b.below / b.scored - a.below / a.scored || a.skill.localeCompare(b.skill));
  const strengths = skills.filter(s => s.scored > 0 && s.below === 0)
    .sort((a,b) => b.scored - a.scored || a.skill.localeCompare(b.skill));
  return <div className="grid gap-4 sm:grid-cols-2">
    <section aria-label="Skills to revisit">
      <h3 className="font-semibold">Skills to revisit</h3>
      {needs.length ? <ul className="mt-2 space-y-2">{needs.slice(0,skillLimit).map(s =>
        <li key={s.skill}><strong>{s.skill}</strong><br/>{s.below} of {s.scored} scored learners below {target}</li>
      )}</ul> : <p>All recorded IXL scores meet this target.</p>}
    </section>
    <section aria-label="Skills meeting the target">
      <h3 className="font-semibold">Skills meeting the target</h3>
      {strengths.length ? <ul className="mt-2 space-y-2">{strengths.slice(0,skillLimit).map(s =>
        <li key={s.skill}><strong>{s.skill}</strong><br/>{s.scored} of {s.scored} scored learners at or above {target}</li>
      )}</ul> : <p>No skill had every scored learner meet the target.</p>}
    </section>
  </div>;
}

function PracticeGroups({students, target}) {
  const bySkill = new Map();
  for (const student of students) {
    if (student.status !== 'reviewed' || student.score >= target) continue;
    if (!bySkill.has(student.skill)) bySkill.set(student.skill, []);
    bySkill.get(student.skill).push(rowLabel(student));
  }
  const groups = [...bySkill].filter(([,names]) => names.length > 1)
    .sort(([a,aa],[b,bb]) => bb.length - aa.length || a.localeCompare(b));
  return <section aria-label="Suggested practice groups">
    <h3 className="font-semibold">Suggested practice groups</h3>
    {groups.length ? <ul className="mt-2 grid gap-2 sm:grid-cols-2">{groups.map(([skill,names]) =>
      <li key={skill} className="rounded-lg bg-[var(--warm-bg)] p-3">
        <strong>{skill}</strong><p>{names.join(', ')}</p>
        <p className="mt-1 text-xs">Teach one worked example together, then have each learner try a new example independently.</p>
      </li>)}</ul> : <p>No two learners share the same below-target starting skill in this report.</p>}
  </section>;
}

export default function ClassGrowthReport({report, className, evidenceByStudent, onSkillChange, onGoalChange, flaggedGoals}) {
  const reviewed = report.students.filter(student => student.status === 'reviewed');
  const missing = report.students.filter(student => student.status !== 'reviewed');
  const mapCount = report.students.filter(student => student.rit != null).length;
  return <article aria-label="Class growth report" className="space-y-5 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-4 text-sm sm:p-6">
    <header>
      <h2 className="font-serif text-2xl">{className} growth plan</h2>
      <p className="mt-1">{report.subject} · Grade {report.grade} · IXL SmartScore target {report.target}</p>
      <p>IXL report period {report.date_from} through {report.date_to}</p>
      <p className="mt-2 font-semibold">IXL coverage · {reviewed.length} of {report.students.length} learners with scored practice.</p>
      {report.map_term && <p>MAP Growth · {[report.map_subject,report.map_test,report.map_term].filter(Boolean).join(' · ')}.
        {' '}RIT available for {mapCount} of {report.students.length} learners.</p>}
    </header>
    {report.baseline_report && <SavedGoals report={report}/>}
    {reviewed.length > 0 && <>
      <SkillSummary skills={report.skills} target={report.target}/>
      <PracticeGroups students={reviewed} target={report.target}/>
    </>}
    <section aria-label="Individual growth plans">
      <h3 className="font-semibold">Individual growth plans</h3>
      {onGoalChange && reviewed.length > 0 && <p className="text-xs text-[var(--text-mid)]">The lowest scored skill is selected first. Choosing another skill updates the suggested goal. You can edit the goal before saving.</p>}
      <div className="mt-2 grid gap-3 md:grid-cols-2">{reviewed.map(student =>
        <div key={student.student_id} className="break-inside-avoid space-y-1 rounded-lg border border-[var(--border)] p-3">
          <h4 className="font-bold">{rowLabel(student)}</h4>
          {onSkillChange && evidenceByStudent.get(student.student_id)?.length > 1 && <label className="block">Starting skill for {rowLabel(student)}
            <select className="mt-1 block w-full rounded-lg border border-[var(--border)] bg-white p-2" value={student.skill}
              onChange={e => onSkillChange(student.student_id,e.target.value)}>
              {evidenceByStudent.get(student.student_id).map(item =>
                <option key={item.skill} value={item.skill}>{item.skill} · {item.score}</option>)}
            </select>
          </label>}
          <p>{student.skill} · IXL SmartScore {student.score} · Target {report.target}</p>
          {report.map_term && <p>{student.rit == null ? 'No matched MAP score for this assessment.'
            : 'MAP Growth RIT ' + student.rit + ' · ' + (student.map_date || report.map_term)}</p>}
          {onGoalChange ? <label className="block">Practice goal for {rowLabel(student)}
            <textarea rows={3} maxLength={350} value={student.goal || ''} onChange={e => onGoalChange(student.student_id,e.target.value)}
              aria-invalid={flaggedGoals?.has(student.student_id) || undefined}
              aria-describedby={flaggedGoals?.has(student.student_id) ? 'goal-feedback-' + student.student_id : undefined}
              className="mt-1 block w-full rounded-lg border border-[var(--border)] bg-white p-2"/>
            {flaggedGoals?.has(student.student_id) && <span id={'goal-feedback-' + student.student_id} role="alert" className="block text-xs">
              Use only the instructional goal here. Remove names, identifiers, links or contact details to save it.
            </span>}
          </label> : student.goal && <p className="pt-1">{student.goal}</p>}
        </div>)}</div>
    </section>
    {missing.length > 0 && <section aria-label="Learners needing more evidence">
      <h3 className="font-semibold">{countWith(missing.length,'learner')} needing more evidence</h3>
      <ul className="mt-2 space-y-1">{missing.map(student =>
        <li key={student.student_id}><strong>{rowLabel(student)}</strong> · {student.status === 'unmatched'
          ? 'No matched IXL learner.' : 'No usable IXL SmartScore in this scope.'}{student.rit != null && ' MAP Growth RIT ' + student.rit + '.'}</li>)}</ul>
    </section>}
  </article>;
}

function SavedGoals({report}) {
  const earlier = report.baseline_report;
  const scores = report.followup_scores || {};
  const goals = earlier.students.filter(s => s.status === 'reviewed');
  const originalCount = earlier.reviewed_count ?? goals.length;
  const current = new Set(report.students.map(s => s.student_id));
  const total = goals.filter(s => Number.isFinite(scores[s.student_id])).length;
  const met = goals.filter(s => Number.isFinite(scores[s.student_id]) && scores[s.student_id] >= earlier.target).length;
  return <section aria-label="Progress on saved class goals" className="space-y-2">
    <h3 className="font-semibold">Progress on saved class goals</h3>
    <p>{periodLabel(earlier)} compared with {periodLabel(report)} · Earlier target {earlier.target} SmartScore</p>
    <p>{total} of {originalCount} earlier goals have a comparable score. {met} met the earlier target. {originalCount - total} lack a new score.</p>
    {originalCount > goals.length && <p>{originalCount - goals.length} earlier learner records are unavailable.</p>}
    <ul className="space-y-2">{goals.map(s => {
      const score = scores[s.student_id];
      return <li key={s.student_id} className="break-inside-avoid">
        <strong>{rowLabel(s)} · {s.skill}</strong>
        {s.goal && <p>{s.goal}</p>}
        <p>Starting SmartScore {s.score} · {Number.isFinite(score) ? 'New SmartScore ' + score :
          current.has(s.student_id) ? 'No comparable score for this skill in the new export.' : 'Learner outside the new report roster.'}</p>
        {current.has(s.student_id) && <p>{compareGoal(s.score,score,earlier.target,'ixl')}</p>}
      </li>;
    })}</ul>
  </section>;
}
