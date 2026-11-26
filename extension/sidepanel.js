const el = id => document.getElementById(id);
const {id:windowId} = await chrome.windows.getCurrent();
let state = null;
let pending = 0;
let queue = Promise.resolve();
let previewNonce = '';
let staleScope = '';
let messagesKey = '';
let optionsKey = '';
let matchesKey = '';
let filtersKey = '';
let practiceKey = '';
let siteKey='';

function resetForm() {
  previewNonce = '';
  el('share').hidden = true;
  for (const id of ['query','command','title','excerpt']) el(id).value = '';
  el('checked').checked = false;
}

function render(next) {
  const scope = JSON.stringify([next.pair, next.attachment?.id, next.snapshot.taskId]);
  if (scope !== staleScope) { resetForm(); staleScope = scope; }
  state = next;
  const paired = Boolean(next.pair);
  const options = JSON.stringify(next.choices);
  if (options !== optionsKey) {
    optionsKey = options;
    el('class').replaceChildren(new Option('Choose an open class', ''));
    next.choices.forEach(c => el('class').add(new Option(c.name + ' · tab ' + c.tabId, c.key)));
  }
  el('class').value = next.pair;
  el('pairHelp').textContent = paired ? '' : next.choices.length
    ? 'Choose which class and Lulia conversation to use.' : 'Open Lulia, sign in, and select a class in this Chrome window.';
  el('source').textContent = next.attachment ? 'Attached tab · ' + next.attachment.host : 'Click the Lulia toolbar icon on a teaching site to attach its tab.';
  el('conversation').hidden = !paired;
  const site=next.siteWork;
  el('siteWork').hidden=!paired || next.attachment?.mode!=='resource';
  el('workTab').hidden=next.siteArmed;
  el('siteStop').hidden=!next.siteArmed && !site;
  el('siteChoices').hidden=site?.stage!=='private';
  el('siteReview').hidden=site?.stage!=='review';
  el('sitePolicyLine').textContent=next.sitePolicy?.reason || '';
  el('sitePolicyLink').hidden=!next.sitePolicy?.source;
  if (next.sitePolicy?.source) el('sitePolicyLink').href=next.sitePolicy.source;
  const siteScope=JSON.stringify([scope,site?.stage,site?.nonce]);
  if (siteKey!==siteScope) {
    siteKey=siteScope;
    el('sitePrivate').replaceChildren(new Option('Choose…',''),...(site?.options || []).map((o,i)=>new Option(o,String(i))));
    el('siteChoiceLabel').textContent=site?.label || 'Choose on this site';
    el('siteSummary').textContent=site?.stage==='review' ? site.label+' on '+next.attachment.host : '';
    el('siteFields').replaceChildren(...(site?.fields || []).map(f=>{ const li=document.createElement('li'); li.textContent=f; return li; }));
  }
  el('resources').hidden = !paired || next.attachment?.mode !== 'resource';
  el('practice').hidden = !paired || !next.snapshot.taskId || next.attachment?.mode !== 'resource';
  const step = next.practice;
  const stage = step?.stage;
  el('preparePractice').hidden = !!step;
  el('practiceChoices').hidden = stage !== 'choose';
  el('practiceReview').hidden = stage !== 'review';
  el('cancelPractice').hidden = !['choose','review'].includes(stage);
  el('checkPractice').hidden = stage !== 'sent';
  const pk = JSON.stringify([scope,step?.nonce,stage]);
  if (practiceKey !== pk) {
    practiceKey = pk;
    el('practiceAllowed').checked = false;
    for (const [id,items] of [['practiceStudent',step?.students],['practiceActivity',step?.activities]]) {
      el(id).replaceChildren(new Option('Choose…',''),...(items || []).map((name,i) => new Option(name,String(i))));
    }
    const className = next.choices.find(c => c.key === next.pair)?.name;
    el('practiceSummary').textContent = stage === 'review' ? step.verb + ' “' + step.activity + '” to ' + step.student +
      ' on ' + next.attachment.host + '. Lulia follow-up will use ' + className + '.' : '';
    el('confirmPractice').textContent = step?.verb === 'Suggest' ? 'Confirm suggestion' : 'Confirm assignment';
  }
  el('provider').hidden = !next.attachment || next.attachment.mode === 'resource';
  const provider = next.attachment?.provider === 'ixl' ? 'IXL' : next.attachment?.provider === 'quill' ? 'Quill' : 'Report';
  const fixture = next.attachment?.mode === 'fixture';
  el('providerTitle').textContent = fixture ? 'Fictional report fixture' : provider + ' report';
  const guide = next.providerSteps;
  el('providerSteps').hidden = !guide;
  el('providerPractice').textContent = guide?.practiceRef || '';
  el('providerTitle').textContent = guide ? provider + ' practice' : el('providerTitle').textContent;
  el('providerHelp').hidden = !!guide;
  if (guide) {
    const diagnostic = guide.evidenceKind === 'diagnostic';
    el('providerDirections').textContent = guide.provider === 'ixl'
      ? 'In Learning, find this skill by name or permanent ID. Open the star menu, choose your class and select the star beside your intended student. Check the selected name in IXL.'
      : diagnostic
        ? 'In My Diagnostics, open your class diagnostic and Practice Recommendations. Check the intended student and pack, review the other selections, then choose Assign activity packs and the release method.'
        : 'In Assign Activities, find this practice. On Review and assign, select the class and intended student. Check the activities and recipients before assigning the pack.';
    el('providerInstructions').href = guide.provider === 'ixl'
      ? 'https://www.ixl.com/help-center/article/2946680/is_there_a_way_to_suggest_skills_to_students'
      : diagnostic
        ? 'https://support.quill.org/en/articles/1589522-how-do-i-assign-practice-recommendation-activities'
        : 'https://support.quill.org/en/articles/3463368-how-do-i-navigate-the-assign-activities-page';
  }
  el('providerHelp').textContent = fixture ? 'Open this developer fixture in the selected class for local review.' :
    'Download your official ' + provider + (provider === 'Quill' ? ' Premium' : '') + ' CSV, then use Share a Report in Lulia to review it. You can also give Lulia your class totals.';
  el('report').hidden = !fixture || !paired;
  el('import').hidden = next.attachment?.mode !== 'export' || !paired;
  el('guide').hidden = next.attachment?.mode !== 'export';
  el('guide').href = next.attachment?.provider === 'ixl'
    ? 'https://www.ixl.com/help-center/article/2441328/how_do_i_export_my_students__scores'
    : 'https://support.quill.org/en/articles/1049942-how-do-i-use-the-data-export-feature-quill-premium';
  const mk = JSON.stringify(next.snapshot.messages);
  if (messagesKey !== mk) {
    messagesKey = mk;
    const list = el('messages');
    list.replaceChildren(...next.snapshot.messages.map(m => {
      const row = document.createElement('li'), who = document.createElement('strong');
      who.textContent = m.role === 'user' ? 'You' : 'Lulia';
      row.append(who, document.createTextNode(m.text)); return row;
    }));
    list.scrollTop = list.scrollHeight;
  }
  el('status').textContent = next.snapshot.status;
  const matchKey = JSON.stringify(next.matches);
  if (next.filters.length && !el('query').value) el('query').value = next.query;
  const fk = JSON.stringify(next.filters);
  if (fk !== filtersKey) {
    filtersKey = fk;
    el('filters').replaceChildren(...next.filters.map(filter => {
      const label = document.createElement('label'), select = document.createElement('select');
      label.append(document.createTextNode(filter.name));
      select.name = filter.name;
      for (const opt of filter.options) select.add(new Option(opt.label,opt.value));
      select.value = filter.value; label.append(select); return label;
    }));
  }
  if (matchesKey !== matchKey) {
    matchesKey = matchKey;
    el('results').replaceChildren(...next.matches.map((title,index) => {
      const row = document.createElement('li'), button = document.createElement('button');
      button.type = 'button'; button.textContent = title;
      button.onclick = () => act('choose',{index,title});
      row.append(button); return row;
    }));
  }
  const preview = next.preview;
  el('share').hidden = !preview;
  if (preview && preview.nonce !== previewNonce) {
    previewNonce = preview.nonce;
    el('title').value = preview.title;
    el('excerpt').value = preview.excerpt;
    el('checked').checked = false;
  }
  el('info').textContent = next.info || '';
}
function act(type, data = {}) {
  if (pending && type === 'state') return Promise.resolve(false);
  const packet = {type,windowId, pair:state?.pair, taskId:state?.snapshot.taskId,
    attachmentId:state?.attachment?.id || '', ...data};
  pending++;
  const request = queue.then(() => deliver(type,packet));
  queue = request.finally(() => { pending--; });
  return request;
}
async function deliver(type, packet) {
  try {
    const response = await chrome.runtime.sendMessage(packet);
    if (!response?.ok) throw new Error(response?.error || 'Reconnect Lulia to continue.');
    if (type !== 'state') el('problem').textContent = '';
    render(response);
    return true;
  } catch (error) {
    el('problem').textContent = error.message; return false;
  }
}

el('open').onclick = () => act('open');
el('class').onchange = event => act('pair',{key:event.target.value});
el('stop').onclick = () => act('stop');
el('workTab').onclick=()=>act('workTab');
el('siteStop').onclick=()=>act('siteStop');
el('siteConfirm').onclick=()=>act('siteConfirm',{nonce:state.siteWork?.nonce,confirmed:true});
el('siteChoices').onsubmit=e=>{
  e.preventDefault();
  if (el('sitePrivate').value!=='') void act('siteChoose',{nonce:state.siteWork?.nonce,index:Number(el('sitePrivate').value)});
};
el('report').onclick = () => act('report');
el('import').onclick = () => act('import');
el('preview').onclick = () => act('preview');
el('preparePractice').onclick = () => act('preparePractice');
el('practiceChoices').onsubmit = e => {
  e.preventDefault();
  void act('reviewPractice',{nonce:state.practice.nonce,studentIndex:Number(el('practiceStudent').value),activityIndex:Number(el('practiceActivity').value)});
};
el('practiceReview').onsubmit = e => {
  e.preventDefault();
  void act('confirmPractice',{nonce:state.practice.nonce,confirmed:el('practiceAllowed').checked});
};
el('checkPractice').onclick = () => act('checkPractice',{nonce:state.practice.nonce});
el('cancelPractice').onclick = () => act('cancelPractice',{nonce:state.practice.nonce});
el('ask').onsubmit = async e => {
  e.preventDefault();
  if (await act('command',{text:el('command').value})) el('command').value = '';
};
el('search').onsubmit = e => {
  e.preventDefault();
  const filters = Object.fromEntries([...el('filters').querySelectorAll('select')].map(s => [s.name,s.value]));
  void act('search',{query:el('query').value,filters});
};
el('share').onsubmit = e => {
  e.preventDefault();
  void act('share',{nonce:previewNonce, resource:{title:el('title').value,excerpt:el('excerpt').value,reviewed:el('checked').checked}});
};
await act('state');
setInterval(() => { if (!document.hidden) void act('state'); }, 1400);
document.addEventListener('visibilitychange', () => { if (!document.hidden) void act('state'); });
