// node files_gate.test.js
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const context = {};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, 'files_gate.js'), 'utf8'), context);

const call = (uri) => context.handler({ request: { uri } });

const served = {
  '/lulia-activities/activities/abc/index.html': '/activities/abc/index.html',
  '/lulia-generated/worksheets/a/sheet.pdf': '/worksheets/a/sheet.pdf',
  '/lulia-generated/decks/r/s001.png': '/decks/r/s001.png',
  '/lulia-generated/hotspots/i.png': '/hotspots/i.png',
  '/lulia-generated/library/pd/v.mp4': '/library/pd/v.mp4',
};
for (const [uri, origin] of Object.entries(served)) {
  assert.strictEqual(call(uri).uri, origin, uri);
}

const blocked = [
  '/lulia-uploads/images/t/i/photo.png',
  '/lulia-generated/plans/p.pdf',
  '/lulia-generated/uploads/u.pdf',
  '/lulia-generated/videos/v.mp4',
  '/lulia-generated/library/uploads/v.mp4',
  '/lulia-generated/images/t/i/a.png',
  '/lulia-generated/private/t/uploads/u.pdf',
  '/lulia-generated/library/pd/%2e%2e/uploads/v.mp4',
  '/lulia-generated/library/pd/..%2fuploads/v.mp4',
  '/',
  '/lulia-generated/assignments/a/v1/teacher.pdf',
  '/lulia-generated/assignments/a/v1/student.pdf',
  '/lulia-generated/coded/a/v1/class_set_x.pdf',
  '/lulia-scans/batch/page.jpg',
  '/lulia-templates/x.docx',
  '/lulia-uploads/other/secret.pdf',
  '/lulia-activities/other/x.html',
  '/lulia-generated/worksheets/../assignments/a/v1/teacher.pdf',
  '/lulia-generated/worksheets/',
  '/lulia-backups/postgres/lulia_db.dump',
  '/lulia-worksheets/anything.pdf',
];
for (const uri of blocked) {
  assert.strictEqual(call(uri).statusCode, 403, uri);
}
console.log(`files gate: ${Object.keys(served).length} served, ${blocked.length} blocked`);
