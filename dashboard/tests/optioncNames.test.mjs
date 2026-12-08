import assert from 'node:assert/strict';
import test from 'node:test';
import { fillMessage, officialName, optioncNames, spellingPayload, spellingQuestions } from '../src/lib/optioncNames.mjs';

// Every name below is made up.
const nonce = '6d19d92a-765a-4137-bd41-0295de353802';
const opener = {};
const student = (id, number, name) => ({ student_id: id, class_number: number, display_name: name });
const roster = [
  student('s1', 1, "Jay'lyn Rivers"), student('s2', 2, 'Maya Flint'), student('s3', 3, 'Nichole Winters'),
  student('s4', 4, 'Tobi Okafor'), student('s5', 5, null),
];
const page = ["Rivers, Jae'lyn", 'Flint, Maya', 'Winters, Nicole', 'Okafor, Tobi'];

test("only the OptionC page that opened this window can hand names over, and only names", () => {
  const event = { origin: 'https://nextgensms.optionc.com', source: opener,
    data: { type: 'lulia-optionc-names', nonce, bookmark: 8, classId: 'c1', className: '6 Mathematics', missing: ["Jay'lyn Rivers"], page } };
  assert.deepEqual(optioncNames(event, opener, nonce), event.data);
  for (const changed of [
    { ...event, origin: 'https://optionc.com.example.com' },
    { ...event, origin: 'http://nextgensms.optionc.com' },
    { ...event, source: {} },
    { ...event, data: { ...event.data, nonce: 'other' } },
    { ...event, data: { ...event.data, type: 'lulia-optionc-grades' } },
    { ...event, data: { ...event.data, missing: [] } },
    { ...event, data: { ...event.data, page: [] } },
    { ...event, data: { ...event.data, page: [...page, 7] } },
    { ...event, data: { ...event.data, page: [...page, 'x'.repeat(121)] } },
    { ...event, data: { ...event.data, missing: Array(301).fill('Maya Flint') } },
    { ...event, data: { ...event.data, classId: null } },
  ]) assert.equal(optioncNames(changed, opener, nonce), null);
  assert.equal(optioncNames(event, null, nonce), null, 'a window nobody opened');
});

test("the gradebook's spelling is written the way Lulia's list writes a name", () => {
  assert.equal(officialName("Rivers, Jae'lyn", "Jay'lyn Rivers"), "Jae'lyn Rivers");
  assert.equal(officialName("Rivers, Jae'lyn", "Rivers, Jay'lyn"), "Rivers, Jae'lyn");
  assert.equal(officialName('  Nicole   Winters ', 'Nichole Winters'), 'Nicole Winters');
  assert.equal(officialName('Reed-Powell, José M.', 'Jose Reed-Powell'), 'José M. Reed-Powell');
  for (const bad of ['', 'Rivers,', ', Jae', 'A, B, C', 'Winters, Nicole (504)', '=HYPERLINK("x"), Nicole', 'Winters, Nicole 2', 'W'.repeat(81)]) {
    assert.equal(officialName(bad, 'Nichole Winters'), null, bad);
  }
});

test('a near spelling on the page is asked about, with the name Lulia would write', () => {
  const found = spellingQuestions(roster, ["Jay'lyn Rivers", 'Nichole Winters'], page);
  assert.deepEqual(found.questions, [
    { student_id: 's1', name: "Jay'lyn Rivers", school: "Rivers, Jae'lyn", official: "Jae'lyn Rivers" },
    { student_id: 's3', name: 'Nichole Winters', school: 'Winters, Nicole', official: 'Nicole Winters' },
  ]);
  assert.deepEqual(found.unplaced, []);
  assert.deepEqual(found.unknown, []);
});

test('a page name that is another student of the class is that student, never a second spelling', () => {
  // Two students with nearly the same name: the page's "Winters, Nicole" is the other one, who had no score to copy.
  const twins = [...roster, student('s6', 6, 'Nicole Winters')];
  const found = spellingQuestions(twins, ['Nichole Winters'], page);
  assert.deepEqual(found.questions, []);
  assert.deepEqual(found.unplaced, ['Nichole Winters']);
});

test('a page name nearly two students of the class is never offered', () => {
  // "Nicolle Winters" had no score, so she was not copied, and the page does not have her under that spelling either.
  const two = [...roster, student('s6', 6, 'Nicolle Winters')];
  assert.deepEqual(spellingQuestions(two, ['Nichole Winters'], page).questions, []);
  // A student who is on the page under their own name is out of it, however near their name is.
  const near = [...roster, student('s7', 7, 'Nicole Winter')];
  const found = spellingQuestions(near, ['Nichole Winters'], [...page, 'Winter, Nicole']);
  assert.deepEqual(found.questions.map((q) => q.student_id), ['s3']);
});

test('a missing student with nobody like them on the page is not asked about, and another class is told apart', () => {
  const found = spellingQuestions(roster, ['Tobi Okafor', 'Zed Nobody', "Jay'lyn Rivers"], ["Rivers, Jae'lyn", 'Flint, Maya']);
  assert.deepEqual(found.questions.map((q) => q.name), ["Jay'lyn Rivers"]);
  assert.deepEqual(found.unplaced, ['Tobi Okafor']);
  assert.deepEqual(found.unknown, ['Zed Nobody']);
  // A page name Lulia would not keep as a name is not offered.
  assert.deepEqual(spellingQuestions(roster, ['Nichole Winters'], ['Winters, Nicole (504)']).questions, []);
});

test('saving changes only the spelling: every student keeps their id and number', () => {
  const { questions } = spellingQuestions(roster, ["Jay'lyn Rivers", 'Nichole Winters'], page);
  const agreed = [questions[0]];                               // the teacher said the second is another student
  assert.deepEqual(spellingPayload(roster, agreed), { keeps_ids: true, students: [
    { class_number: 1, display_name: "Jae'lyn Rivers", student_id: 's1' },
    { class_number: 2, display_name: 'Maya Flint', student_id: 's2' },
    { class_number: 3, display_name: 'Nichole Winters', student_id: 's3' },
    { class_number: 4, display_name: 'Tobi Okafor', student_id: 's4' },
    { class_number: 5, display_name: null, student_id: 's5' },
  ] });
  assert.equal(spellingPayload(roster.slice(1), agreed), null, 'the student is no longer on the list');
  assert.deepEqual(fillMessage(nonce, agreed), { type: 'lulia-optionc-fill', nonce, pairs: [["Jay'lyn Rivers", "Rivers, Jae'lyn"]] });
});
