import test from 'node:test';
import assert from 'node:assert/strict';
import { classroomAlertHref, classroomAlertLine, classroomHeading, classroomPending, classroomWaiting } from '../src/lib/classroomAlerts.mjs';
import { menuMark } from '../src/lib/menuMarks.mjs';

const first = { course_id: 'a', coursework_id: '1', pending: 1, late: 1, resubmitted: 1 };
const second = { course_id: 'a', coursework_id: '2', pending: 3, late: 2, resubmitted: 2 };

test('a late resubmission is one new item and both details are visible', () => {
  assert.equal(classroomAlertLine(first), 'Resubmitted late');
  assert.equal(classroomAlertLine({ ...first, late: 0 }), 'Resubmitted');
  assert.equal(classroomAlertLine({ ...first, resubmitted: 0 }), 'Turned in late');
  assert.equal(classroomAlertLine({ ...first, late: 0, resubmitted: 0 }), 'Turned in');
  assert.equal(classroomAlertLine(second), '3 submissions · 2 late · 2 resubmitted');
  assert.equal(classroomPending([first, second]), 4);
  assert.equal(classroomHeading([first, second]), '4 new Classroom submissions');
});

test('quiz alerts count responses, including on a shared quiz, separately from Classroom turn-ins', () => {
  const response = { ...first, source: 'forms', shared: true };
  const quiz = { ...response, pending: 2, shared: false };
  assert.equal(classroomHeading([response]), '1 new quiz response');
  assert.equal(classroomAlertLine(response), '1 response · 1 resubmitted · Shared quiz · May include responses from other classes');
  assert.equal(classroomAlertLine(quiz), '2 responses · 1 resubmitted');
  assert.equal(classroomHeading([first, quiz]), '1 new Classroom submission and 2 new quiz responses');
  assert.deepEqual(menuMark('/grades', { papers: 2 }, [response, quiz]), {
    text: '5', label: '2 papers to review and 3 new quiz responses',
  });
});

test('the Grades mark names new work and drafts separately and leaves other marks alone', () => {
  assert.deepEqual(menuMark('/grades', { papers: 0 }, [first]), { text: '1', label: '1 new Classroom submission' });
  assert.deepEqual(menuMark('/grades', { papers: 1 }, [first, second]),
    { text: '5', label: '1 paper to review and 4 new Classroom submissions' });
  assert.equal(menuMark('/grades', { papers: 99 }, [first]).text, '99+');
  assert.equal(menuMark('/grades', {}, []), null);
  assert.equal(menuMark('/grades', null), null);
  assert.equal(menuMark('/next-week', { draft_week: true }, [first]).text, 'Draft');
  assert.equal(menuMark('/dashboard', {}, [first]), null);
});

test('Slides answer alerts do not claim a turn-in, and mixed assignments count each copy once', () => {
  const slides = { ...second, source: 'slides', direct: 2, late: 1, resubmitted: 1 };
  assert.equal(classroomAlertLine(slides), 'Resubmitted late · 2 copies with all answer boxes filled in');
  assert.equal(classroomHeading([slides]), '1 new Classroom submission and 2 Slides copies with new answers');
  const typed = { ...slides, direct: 1, pending: 1, late: 0, resubmitted: 0 };
  assert.equal(classroomHeading([typed]), '1 Slides copy with new answers');
  assert.doesNotMatch(classroomAlertLine(typed), /turned in|submission/i);
  assert.equal(menuMark('/grades', { papers: 2 }, [slides]).text, '5');
});

test('blocked checks are actionable without counting them as student work', () => {
  const blocked = { ...first, source: 'slides', pending: 0, needs_access: 4 };
  const consent = { source: 'slides', consent_required: true, pending: 0, needs_access: 0 };
  assert.equal(classroomPending([blocked, consent]), 0);
  assert.equal(classroomWaiting([blocked]), 1);
  assert.equal(classroomAlertLine(blocked), 'Google Drive access needed for 4 copies');
  assert.equal(classroomHeading([consent]), 'Review Slides permissions');
  assert.equal(classroomAlertHref(consent), '/grades/classroom');
  assert.equal(classroomAlertHref({ ...first, consent_required: true }), '/grades/classroom?course=a&work=1');
  assert.equal(classroomAlertHref(blocked), '/grades/classroom?course=a&work=1');
  assert.deepEqual(menuMark('/grades', {}, [blocked]), { text: '1', label: 'Google Drive access needed' });
  assert.equal(classroomWaiting([{ ...blocked, pending: 1 }]), 1);
  assert.equal(classroomAlertLine({ ...blocked, pending: 1 }), 'Resubmitted late · Google Drive access needed for 4 copies');
});

test('the link opens just the assignment and carries no student details', () => {
  assert.equal(classroomAlertHref({ ...first, title: 'Work', student_id: 'private' }), '/grades/classroom?course=a&work=1');
  assert.equal(classroomAlertHref({ course_id: 'a?b', coursework_id: '1&2' }), '/grades/classroom?course=a%3Fb&work=1%262');
});
