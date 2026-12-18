import test from 'node:test';
import assert from 'node:assert/strict';
import { detectPackage, packageDraft, previewRequest, packageDefaults, reschedulePackage } from '../src/lib/packageRequest.mjs';

const now = new Date(2027, 0, 13, 10);
test('retry a shorter holiday week without dropping selected formats, style or quiz timing', () => {
  const original = {mode:'unit', formats:['worksheet','quiz_test'], profiles:['gifted_enriched'], quiz_day:'fri', illustrated:true};
  const days = ['2027-01-12','2027-01-14','2027-01-15'];
  const update = reschedulePackage(original, days);
  assert.deepEqual(update,{days:3,expected_dates:days,package_request:original});
  assert.throws(() => reschedulePackage(original, days.slice(0,2)), /quiz day/);
  assert.equal(reschedulePackage(original, days.slice(-1)).package_request.mode,'lesson');
});
const topic = 'Create a five-day fifth-grade unit on ecosystems with illustrated worksheets, teaching slides, vocabulary activities, differentiated assignments and a Friday quiz.';

test('a single natural language request gives an explicit, dated package without publishing', () => {
  assert.equal(detectPackage(topic), 'unit');
  const draft = packageDraft(topic, {}, now);
  const request = previewRequest('class', topic, draft);
  assert.equal(request.week_start, '2027-01-18');
  assert.deepEqual(request.expected_dates, ['2027-01-18','2027-01-19','2027-01-20','2027-01-21','2027-01-22']);
  assert.equal(request.note, topic);
  assert.equal(request.package_request.formats.length, 12);
  assert.equal(request.package_request.quiz_day, 'fri');
  assert.equal(request.package_request.illustrated, true);
  assert.equal(request.sync_to_classroom, undefined);
  assert.equal(request.teacher_id, undefined);
  assert.equal(draft.suggestSupport, true);
  assert.deepEqual(request.package_request.profiles, []);
});

test('avoid sending ordinary worksheets and assessment prompts to Week Plan', () => {
  for (const prompt of ['Practice unit rates', 'Make a unit test on fractions', 'A worksheet for my lesson on heat', 'Complete the unit rate table', 'Quiz on our unit about bees', 'The lesson plan rubric']) {
    assert.equal(detectPackage(prompt), null, prompt);
  }
  assert.equal(detectPackage('Create a complete lesson on different ways to make 10.'), 'lesson');
  assert.equal(detectPackage('Plan a three-day unit on the moon'), 'unit');
  assert.equal(detectPackage('Create an instructional package about motion'), 'lesson');
  assert.equal(detectPackage('Build a lesson with slides, an exit ticket and a student worksheet'), 'lesson');
});

test('negative lists and a teacher-chosen lesson date cannot add work or hidden restrictions', () => {
  const limited = packageDraft('Plan a full unit with no gifted support, homework or quizzes. Include student slides.',{},now);
  assert.deepEqual(limited.profiles, []);
  assert.ok(!limited.formats.includes('quiz_test') && !limited.formats.includes('homework_packet'));
  assert.ok(limited.formats.includes('student_slides'));
  const lesson = packageDraft('A complete lesson without homework or quizzes with gifted support',{},now);
  assert.deepEqual(lesson.profiles,['gifted_enriched']);
  assert.ok(!lesson.formats.includes('quiz_test'));
  const manual = packageDraft(topic,{mode:'lesson', date:'2027-01-11',quizDay:'fri'}, now);
  assert.equal(manual.issue,'');
  assert.equal(manual.quizDay,null);
});

test('explicit overrides beat inferred choices, including disabled drawings and class-only settings', () => {
  const draft = packageDraft('A full lesson with no illustrations, no homework and no quiz, ink saver', {}, now);
  const req = previewRequest('class','A full lesson',draft);
  assert.deepEqual(req.expected_dates, ['2027-01-13']);
  assert.equal(req.package_request.illustrated,false);
  assert.equal(req.print_look,'ink_saver');
  assert.ok(!req.package_request.formats.includes('homework_packet'));
  assert.ok(!req.package_request.formats.includes('quiz_test'));
  const manual = packageDraft(topic,{mode:'lesson',date:'2027-01-12',formats:['worksheet'],illustrated:false},now);
  assert.equal(manual.quizDay, null);
  assert.equal(previewRequest('class',topic,manual).days,1);
  assert.equal(packageDraft('Plan a 3-day unit',{},now).days,3);
});

test('never silently shorten a request or put an assessment on a different weekday', () => {
  for (const prompt of ['Plan a 7-day unit','Make a two-week unit','Plan a three-day unit with a Friday quiz']) {
    const draft = packageDraft(prompt,{date:'2027-01-18'},now);
    assert.ok(draft.issue, prompt);
  }
  assert.ok(packageDraft(topic,{date:'2027-01-19'},now).issue);
  assert.ok(packageDraft(topic,{date:'2027-01-16'},now).issue);
});

test('suggestions bind only to actual worksheets in a reopened, unapproved package', () => {
  const day = (id,formats) => ({day:id,work_orders:formats.map(output_template_id => ({output_template_id}))});
  const preview = {day_shape:{package_request:{profiles:['ell_beginner'],illustrated:true}},daily_plans:[
    day('mon',['worksheet','quiz_test']), day('tue',['teacher_guide'])]};
  assert.deepEqual(packageDefaults(preview),{images:['mon'],copies:{'mon/worksheet':['ell_beginner']}});
  assert.deepEqual(packageDefaults({...preview,day_shape:{}}),{images:[],copies:{}});
});
