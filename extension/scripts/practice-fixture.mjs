// Local-only teaching site used by both the native-extension and full-dashboard smoke tests.
export function createPracticeFixture() {
  const records = [];
  const skills = {s1:'Fraction models',s2:'Ratio tables',s3:'Clock models'};
  const lesson = '<p>Use this math lesson to compare fraction models, ratio tables, and clocks.</p>';
  let release, pending;
  const pendingPractice = new Promise(resolve => {pending = resolve;});
  let readbacks = 0;
  const report = () => '<table><thead><tr><th>Student</th><th>Skill</th><th>Status</th></tr></thead><tbody>' +
    records.map(row => '<tr><td>'+row.student+'</td><td>'+row.skill+'</td><td>Assigned</td></tr>').join('') + '</tbody></table>';

  function handle(req, res) {
    const path = new URL(req.url,'http://localhost').pathname;
    if (!['/practice','/assign','/practice/result','/practice/no-report'].includes(path)) return false;
    res.setHeader('Content-Type','text/html; charset=utf-8');
    if (path === '/practice') {
      res.end('<main><h1>Individual practice</h1>'+lesson+'<form method="post" action="/assign">' +
        '<label>Student<select name="learner"><option value="">Choose</option><option value="u12">Drew Rowan</option></select></label>' +
        '<label>Skill<select name="skill"><option value="s1">Fraction models</option><option value="s2">Ratio tables</option><option value="s3">Clock models</option></select></label>' +
        '<input type="hidden" name="csrf_token" value="fixture-only"><button>Assign practice</button></form>'+report()+'</main>');
    } else if (path === '/assign' && req.method === 'POST') {
      let body = '';
      req.on('data', part => {body += part;});
      req.on('end', () => {
        const fields = new URLSearchParams(body);
        const skill = fields.get('skill');
        if (fields.get('learner') !== 'u12' || !Object.hasOwn(skills,skill) || fields.get('csrf_token') !== 'fixture-only') {
          res.writeHead(400); res.end(); return;
        }
        records.push({student:'Drew Rowan',skill:skills[skill]});
        const finish = () => { res.writeHead(303,{Location:skill === 's2' ? '/practice/no-report' : '/practice/result'}); res.end(); };
        if (skill === 's3') { release = finish; pending(); } else finish();
      });
    } else if (path === '/practice/result') {
      readbacks++;
      res.end('<main><h1>Practice assignments</h1>'+lesson+report()+'</main>');
    } else if (path === '/practice/no-report') res.end('<main><h1>Submission received</h1>'+lesson+'</main>');
    else { res.writeHead(405); res.end(); }
    return true;
  }
  return {handle, records, pendingPractice, get readbacks() { return readbacks; },
    release() { if (release) { release(); release = null; } }};
}
