'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, ChevronRight, RotateCcw } from 'lucide-react';
import BrandMark from '../BrandMark';
import {
  assignments, classes, clips, demoGroups, fillRows, initialFill, lessons, passages,
  previewFill, report, reviewReport, skills, supportGroup, supportScores,
} from '@/lib/readerDemos.mjs';
import s from './ReaderDemos.module.css';

const defaults = {
  clip: 0, pdf: false, paragraphs: [0, 1], lesson: 0,
  assignment: 0, classroom: '', cutoff: 70, skill: 0,
  fill: false, include: [0, 1], total: 10,
  classConfirmed: false, assignmentConfirmed: false, selected: initialFill,
};

function toggle(list, item) {
  return list.includes(item) ? list.filter(value => value !== item) : [...list, item];
}

function Choice({ label, options, value, onChange }) {
  return <label className={s.field}>{label}
    <select value={value} onChange={event => onChange(Number(event.target.value))}>
      {options.map((option, index) => <option key={option} value={index}>{option}</option>)}
    </select>
  </label>;
}

function Check({ children, checked, onChange }) {
  return <label className={s.check}>
    <input type="checkbox" checked={checked} onChange={event => onChange(event.target.checked)} />
    <span>{children}</span>
  </label>;
}

function Questions({ items }) {
  return <ol className={s.questions}>{items.map(([question, key]) => <li key={question}>
    <strong>{question}</strong><p>Answer key · {key}</p>
  </li>)}</ol>;
}

function step(where, title, body, action, disabled = false) {
  return { where, title, body, action, disabled };
}

function videoSteps(state, set) {
  const clip = clips[state.clip];
  return [
    step('Sample video page', 'Turn a video into a quiz', <>
      <div className={s.film}>
        <svg viewBox="0 0 180 104" width="150" aria-hidden="true">
          <rect width="180" height="104" rx="9" fill="#b5d8d0" />
          <path d="M11 27Q16 11 34 11H67Q85 15 75 43L54 86Q48 98 26 89Q8 79 11 27Z"
            fill="#f6db87" stroke="#518275" strokeWidth="4" />
          <path d="M106 29Q114 7 142 11T164 41L166 70Q162 100 123 89T106 29Z"
            fill="#8bc38e" stroke="#518275" strokeWidth="4" />
          <circle cx="37" cy="42" r="14" fill="#d67959" />
          <circle cx="137" cy="67" r="15" fill="#518275" />
          <path d="M40 69l8 2M52 24l9 4M149 35l-2-8M121 40l7-4" stroke="#fffade" strokeWidth="7" strokeLinecap="round" />
        </svg>
        <div><strong>All about cells</strong><p>Two clips with captions</p></div>
      </div>
      <p>On a video page, click the three books in Chrome’s toolbar. Here, choose <strong>Open Reader</strong> to practice.</p>
    </>, 'Open Reader'),
    step('Reader · Video', 'Which clip will you use?', <>
      <Choice label="Video" options={clips.map(item => item.title)} value={state.clip} onChange={clip => set({ clip })} />
      <p>{clip.detail}</p>
    </>, 'Quiz'),
    step('Lulia · Create', 'Check your video', <>
      <p className={s.note}><strong>{clip.title}</strong><br />{clip.detail}</p>
      <p>Grade 6 Science · Quiz · 2 questions</p>
      <p>In Create, check that Lulia found the right clip and can use its captions.</p>
    </>, 'Make quiz'),
    step('Sample result · Quiz', clip.title, <Questions items={clip.questions} />),
  ];
}

function readingSteps({ pdf, paragraphs }, set) {
  const action = pdf ? 'Quiz' : 'Reading check';
  const selected = passages.filter((_, index) => paragraphs.includes(index));
  return [
    step('Sample reading', 'How plants move water', <>
      <Choice label="Source" options={['Article', 'Sample PDF']} value={Number(pdf)} onChange={value => set({ pdf: !!value })} />
      <p>{pdf ? 'For a PDF, choose a file in Lulia. This example has two sample pages ready.' :
        'Reader recognizes the article on the page. Try making questions from just part of it.'}</p>
    </>, 'Open Reader'),
    step(pdf ? 'Reader · PDF' : 'Reader · Article', 'Make questions from this reading',
      <p>{pdf ? 'Choose Quiz and review the pages in Lulia.' : 'Choose Reading check to ask about the main idea and supporting details.'}</p>, action),
    step(pdf ? 'Lulia · Sample PDF' : 'Reader · Article', pdf ? 'Check the sample pages' : 'Choose the paragraphs', <>
      {passages.map(({ text }, index) => <Check key={text} checked={paragraphs.includes(index)}
        onChange={() => set({ paragraphs: toggle(paragraphs, index) })}>
        {pdf && <strong>Page {index + 1} · </strong>}{text}
      </Check>)}
      {!selected.length && <p role="status">Select at least one {pdf ? 'page' : 'paragraph'}.</p>}
    </>, pdf ? 'Review text' : 'Review in Lulia', !selected.length),
    step('Lulia · Create', 'Check the selected text', <>
      <p>Grade 6 Science · {action}</p>
      <p className={s.note}>{selected.map(item => item.text).join(' ')}</p>
    </>, 'Create material'),
    step('Sample result', action, <Questions items={selected.map(item => item.question)} />),
  ];
}

function lessonSteps(state, set) {
  const lesson = lessons[state.lesson];
  return [
    step('Sample textbook', 'Plan a quick exit ticket', <>
      <Choice label="Lesson" options={lessons.map(item => item.title)} value={state.lesson} onChange={lesson => set({ lesson })} />
      <p>{state.lesson ? 'For another book, choose Textbook lesson and enter your own objective.' :
        'Click the three books on an HMH Ed lesson to see what you can make.'}</p>
    </>, 'Open Reader'),
    step('Reader · Textbook lesson', 'Check the learning objective', <>
      <p className={s.note}>{lesson.detail}</p>
      <p>The objective guides the activity. It doesn’t include any textbook text.</p>
    </>, 'Exit ticket'),
    step('Lulia · Create', 'Check your lesson', <>
      <p>Grade 6 Science · Exit ticket</p><p className={s.note}>{lesson.title}<br />{lesson.detail}</p>
    </>, 'Create material'),
    step('Sample result', 'Exit ticket', <Questions items={[lesson.question]} />),
  ];
}

function Scores({ rows, review = false }) {
  return <table className={s.table}>
    <thead><tr><th>Student</th><th>Points</th>{review && <th>Review</th>}</tr></thead>
    <tbody>{rows.map(({ student, score, reason }) => <tr key={student}>
      <th scope="row">{student}</th><td>{score === null ? 'Blank' : score + '/10'}</td>
      {review && <td>{reason ? 'Skip · ' + reason : 'Matched'}</td>}
    </tr>)}</tbody>
  </table>;
}

function importSteps(state, set, optionc = false) {
  const { assignment, classroom, include } = state;
  const picked = optionc ? include : [assignment];
  const reports = picked.map(index => ({ index, rows: reviewReport(index, classroom) }));
  const count = reports.flatMap(report => report.rows).filter(row => !row.reason).length;
  const total = picked.length + (picked.length === 1 ? ' assignment' : ' assignments');
  const source = optionc ? [
    step('OptionC · Gradebook', 'Open All Assignments',
      <p>Choose Science 6 and click Go. Once scores appear, click the three books on the Gradebook page.</p>, 'Open Reader'),
    step('Reader · Import grades', 'Science 6 · 2 assignments', <>
      <p className={s.note}>{assignments.join(' · ')}<br />10 points each</p>
      <p>Reader uses earned points and skips cumulative grades, class averages and status codes.</p>
    </>, 'Review in Lulia'),
  ] : [
    step('Sample score report', 'Bring scores into Lulia', <>
      <p>Grade 6 Science · 2 assignments</p>
      <table className={s.table}>
        <thead><tr><th>Student</th>{assignments.map(name => <th key={name}>{name}</th>)}</tr></thead>
        <tbody>{report.map(({ student, scores }) => <tr key={student}>
          <th scope="row">{student}</th>
          {scores.map((score, i) => <td key={assignments[i]}>{score === null ? 'Blank' : score + '/10'}</td>)}
        </tr>)}</tbody>
      </table>
    </>, 'Open Reader'),
    step('Reader · Score report', 'Choose one assignment',
      <Choice label="Assignment" options={assignments} value={assignment} onChange={assignment => set({ assignment })} />, 'Import scores'),
    step('Reader · Check the report', assignments[assignment], <>
      <Scores rows={reviewReport(assignment, classes[0])} />
      <p>Check the sample against the report. These scores are out of 10.</p>
    </>, 'Review in Lulia'),
  ];
  return [
    ...source,
    step('Lulia · Gradebook', 'Where do these scores belong?', <>
      <p>From {optionc ? 'OptionC · Science 6' : 'Grade 6 Science · ' + assignments[assignment]}</p>
      <label className={s.field}>Import into this Lulia class
        <select value={classroom} onChange={event => set({ classroom: event.target.value })}>
          <option value="">Choose a class</option>
          {classes.map(name => <option key={name}>{name}</option>)}
        </select>
      </label>
      {classroom && classroom !== classes[0] && <p role="status">No students match this class. Try Grade 6 Science.</p>}
    </>, 'Review scores', classroom !== classes[0]),
    step('Lulia · Review matches', classroom, <>
      {optionc && assignments.map((name, index) => <Check key={name} checked={include.includes(index)}
        onChange={() => set({ include: toggle(include, index) })}>{name}</Check>)}
      {reports.map(({ index, rows }) => <div key={index}>
        <strong>{assignments[index]}</strong><Scores rows={rows} review />
      </div>)}
      <p>{count ? 'A zero counts. Blank scores and unmatched students stay unchanged.' : 'Choose at least one assignment.'}</p>
    </>, 'Import ' + total, !count),
    step('Sample result', count + ' scores would import', <>
      <p>{classroom} · {total}</p>
      <p className={s.note}>In the real gradebook, confirming the import saves these scores in Lulia.{optionc && ' OptionC stays unchanged.'}</p>
    </>),
  ];
}

function reteachSteps({ cutoff, skill }, set) {
  const group = supportGroup(cutoff);
  const topic = skills[skill];
  return [
    step('Sample score report', 'Fractions check', <>
      <p className={s.note}>{supportScores.map(([name, score]) => name + ' ' + (score === null ? 'missing' : score + '%')).join(' · ')}</p>
      <p>Find a group for practice without importing any grades.</p>
    </>, 'Open Reader'),
    step('Reader · Score report', 'Who needs support?', <p>Choose Reteach, review the scores in Lulia and select your Grade 6 Math class.</p>, 'Reteach'),
    step('Lulia · Grade 6 Math', 'Set the cutoff', <>
      <label className={s.field}>Scores below {cutoff}%
        <input type="range" min="50" max="100" step="5" value={cutoff}
          onChange={event => set({ cutoff: Number(event.target.value) })} />
      </label>
      <p className={s.note} role="status">{group.length} of 3 below {cutoff}%{group.length > 0 && ' · ' + group.join(', ')}</p>
      <p>Scores at the cutoff stay out. Lee’s missing score stays separate.</p>
    </>, 'Reteach a skill'),
    step('Lulia · Grade 6 Math', 'Which skill needs practice?', <>
      <p>A score alone can’t identify a misconception. Pick a sample skill to try.</p>
      <Choice label="Skill to reteach" options={skills.map(item => item.name)} value={skill} onChange={skill => set({ skill })} />
    </>, 'Make practice in Create'),
    step('Sample result · Practice', topic.name, <>
      <p>{topic.example}</p><Questions items={[topic.question]} />
      <p>Only the skill and class context go to Create. Grades stay unchanged.</p>
    </>),
  ];
}

function fillSteps(state, set) {
  const { total, classConfirmed, assignmentConfirmed, selected } = state;
  const changes = previewFill(state);
  const sameTotal = total === 10;
  return [
    step('Lulia · Gradebook', 'Copy your reviewed scores', <>
      <p className={s.note}>Grade 6 Science · Plant systems quiz · 10 points</p>
      <p>Use Copy for Reader to include student names. In this practice, the copy and paste buttons only simulate those steps.</p>
    </>, 'Copy for Reader'),
    step('OptionC · Assignment Grades', 'Open Reader on the assignment', <>
      <Choice label="OptionC assignment" options={['Plant quiz · 10 points', 'Plant project · 20 points']}
        value={sameTotal ? 0 : 1} onChange={index => set({ total: index ? 20 : 10,
          classConfirmed: false, assignmentConfirmed: false, selected: initialFill })} />
      <p>On the assignment page, click the three books and choose Fill grades.</p>
    </>, 'Fill grades'),
    step('Reader · Fill grades', 'Paste the reviewed scores',
      <p>In OptionC, click inside the empty box and press Ctrl+V or ⌘V on Mac.</p>, 'Paste sample scores'),
    step('Reader · Fill grades', 'Check what you pasted',
      <p className={s.note}>Plant systems quiz · 10 points<br />
        {fillRows.map(row => row.student + ' ' + row.proposed).join(' · ')}</p>, 'Preview grades'),
    step('Reader · Compare names', 'Is this the same work?', <>
      <p>Compare the roster, section, term and assignment date.</p>
      <p className={s.note}><strong>Lulia</strong> · Grade 6 Science · Plant systems quiz · 10 points<br />
        <strong>OptionC</strong> · Science 6 · {sameTotal ? 'Plant quiz' : 'Plant project'} · {total} points</p>
      {sameTotal ? <>
        <p>Both have the same five students, section A, spring term and April 8 due date.</p>
        <p>On a personal Chrome profile you can remember a class match when offered. This practice won’t save one.</p>
        <Check checked={classConfirmed} onChange={classConfirmed => set({ classConfirmed })}>Use this class</Check>
        <Check checked={assignmentConfirmed} onChange={assignmentConfirmed => set({ assignmentConfirmed })}>Use this assignment once</Check>
      </> : <p role="alert">The point totals differ. Go back and open the 10-point assignment.</p>}
    </>, 'Review changes', !sameTotal || !classConfirmed || !assignmentConfirmed),
    step('Reader · Fill grades', 'Which scores should change?', <>
      <p>Empty boxes start checked. Select each existing grade you want to replace. Reader skips uncertain student matches.</p>
      {fillRows.map(({ student, current, proposed, reason }) => reason ?
        <p key={student}>{student} · {current} · Skip · {reason}</p> :
        <Check key={student} checked={selected.includes(student)}
          onChange={() => set({ selected: toggle(selected, student) })}>
          <strong>{student}</strong> · {current ?? 'Empty'} → {proposed}
        </Check>)}
    </>, 'Apply selected scores', !changes.length),
    step('Sample result · OptionC', 'Review before saving', <>
      <p>Only these boxes would change in the form.</p>
      <p className={s.note}>{changes.map(row => row.student + ' ' + row.proposed + '/10').join(' · ')}</p>
      <p>Check the highlights and press <strong>Save Grades</strong> yourself in OptionC. Reader never presses Save.</p>
    </>),
  ];
}

function optioncSteps(state, set) {
  return [
    step('Sample gradebook', 'Which way are grades moving?', <>
      <Choice label="Direction" options={['OptionC to Lulia', 'Lulia to OptionC']}
        value={Number(state.fill)} onChange={index => set({ ...defaults, fill: !!index })} />
      <p>{state.fill ? 'Preview changes to a single assignment before you save it in OptionC.' :
        'Bring one or more assignments from the class gradebook into Lulia.'}</p>
    </>, state.fill ? 'Send scores' : 'Import grades'),
    ...(state.fill ? fillSteps(state, set) : importSteps(state, set, true)),
  ];
}

const demos = {
  video: videoSteps, reading: readingSteps, lesson: lessonSteps,
  scores: importSteps, reteach: reteachSteps, optionc: optioncSteps,
};

export default function ReaderDemos({ availability = {} }) {
  const [activity, setActivity] = useState('video');
  const [index, setIndex] = useState(0);
  const [state, setState] = useState(defaults);
  const title = useRef(null);
  const focusStep = useRef(false);
  const steps = demos[activity](state, patch => setState(current => ({ ...current, ...patch })));
  const current = steps[index];

  useEffect(() => {
    if (focusStep.current) title.current.focus();
    focusStep.current = false;
  }, [activity, index]);

  function go(next) {
    focusStep.current = true;
    setIndex(next);
  }

  function restart(which) {
    setState(defaults);
    setActivity(which);
    go(0);
    if (index === 0 && which === activity) title.current.focus();
  }

  return <section id="try-reader" className={s.section} aria-labelledby="try-reader-title">
    <h2 id="try-reader-title">Try Reader</h2>
    <p>Practice with fictional examples. Nothing is saved, sent or copied.</p>
    <div className={s.layout}>
      <div className={s.picker}>
        {demoGroups.map(group => <div role="group" aria-label={group.name} key={group.name}>
          <h3>{group.name}</h3>
          {group.items.map(([id, label, icon]) => <button type="button" key={id}
            aria-pressed={activity === id} aria-controls="reader-practice" onClick={() => restart(id)}>
            <img alt="" width="32" height="32" src={'/icons/' + icon} />
            <span>{label}</span><ChevronRight size={17} aria-hidden="true" />
          </button>)}
        </div>)}
      </div>
      <div className={s.panel} id="reader-practice">
        <div className={s.bar}>
          <BrandMark /><strong>Practice only</strong>
          <button type="button" onClick={() => restart(activity)}><RotateCcw size={15} aria-hidden="true" />Restart</button>
        </div>
        <div className={s.body} key={activity + index}>
          <div className={s.meta}><span>{current.where}</span><span>{index + 1} of {steps.length}</span></div>
          <h3 ref={title} tabIndex={-1}>{current.title}</h3>
          {availability[activity] && <p className={s.notice} role="status">{availability[activity]}</p>}
          {current.body}
        </div>
        <div className={s.footer}>
          {index > 0 && <button type="button" onClick={() => go(index - 1)}>
            <ArrowLeft size={16} aria-hidden="true" />Back
          </button>}
          <button type="button" className={'action-primary ' + s.next} disabled={current.disabled}
            onClick={() => current.action ? go(index + 1) : restart(activity)}>
            {current.action || 'Try again'}<ArrowRight size={16} aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  </section>;
}
