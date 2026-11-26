import {capabilityForPanel} from './bridge.mjs';
import {classPointsPanel} from './classPoints.mjs';
import {optioncPanel} from './optioncPanel.mjs';

const el = id => document.getElementById(id);
const {id:windowId} = await chrome.windows.getCurrent();
let state = null;
const dojo = classPointsPanel(el,async(type,data)=>{
  const response=await chrome.runtime.sendMessage({type,windowId,pair:state?.pair,taskId:state?.snapshot.taskId,
    attachmentId:state?.attachment?.id,...data});
  if (!response?.ok) throw new Error(response?.error || 'Reconnect your class in Lulia.');
  return response;
});
const optionC = optioncPanel(el,windowId,()=>state);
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
let trailKey='';
let submitting = null;
let displayedVideo = '';

function resetForm() {
  previewNonce = '';
  el('share').hidden = true;
  for (const id of ['query','command','title','excerpt']) el(id).value = '';
  el('checked').checked = false;
}

function render(next) {
  const safety = next.pageSafety;
  const held = ['warn','block'].includes(safety?.verdict);
  const scope = JSON.stringify([next.pair, next.attachment?.id, next.snapshot.taskId, held && (safety.nonce || safety.verdict)]);
  if (scope !== staleScope) { resetForm(); staleScope = scope; }
  if (state?.focus?.activeId !== next.focus?.activeId || state?.attachment?.id !== next.attachment?.id)
    el('focusHelp').textContent = '';
  state = next;
  dojo.sync(next);
  optionC.render(next);
  const paired = Boolean(next.pair);
  if (submitting && (submitting.taskId !== next.snapshot.taskId || submitting.pair !== next.pair || held ||
    next.snapshot.working || (submitting.choiceUrl &&
      (!next.snapshot.videoChoicePending || submitting.choiceUrl !== next.snapshot.worksheetVideo?.url)))) submitting = null;
  const waiting = !!submitting && Date.now() < submitting.until;
  const missed = !!submitting && !waiting;
  const working = !held && (waiting || next.snapshot.working === true);
  const target = next.attachment;
  const away = next.focus?.away;
  const hostname = target?.provider === 'ixl' ? 'IXL' : target?.provider === 'quill' ? 'Quill' :
    target?.provider === 'optionc' ? 'OptionC' : target?.provider === 'classdojo' ? 'ClassDojo' :
    target?.provider === 'youtube' ? 'YouTube' : target?.host || 'the attached tab';
  const room = next.choices.find(c=>c.key===next.pair)?.name;
  const needsTeacher = held || next.optioncReview || ['review','private'].includes(next.siteWork?.stage) ||
    ['review','choose'].includes(next.practice?.stage) || next.snapshot.videoChoicePending ||
    (!!paired && (target?.mode==='export' || target?.provider==='classdojo'));
  const targetStatus = away ? 'You switched tabs. Still attached to ' : needsTeacher ? 'Waiting for you · ' :
    working || next.siteWork || next.optioncWorking ? 'Working in ' : 'Attached to ';
  const targetText = targetStatus + hostname + (room ? ' · '+room : '');
  el('workingTarget').hidden = !target;
  el('workingTarget').dataset.host = target?.host || '';
  if (el('targetLabel').textContent !== targetText) el('targetLabel').textContent = targetText;
  el('focusActions').hidden = !target || !away;
  el('attachFocused').hidden = !!next.focus?.dashboard;
  el('returnAttached').textContent = 'Return to '+hostname;
  el('markLabel').hidden = !target || !chrome.permissions?.request;
  el('markGroup').checked = !!next.focus?.grouped;
  const progress = el('taskProgress');
  progress.classList.toggle('inProgress',working);
  el('working').hidden = !working;
  el('ask').querySelector('button.primary').disabled = working;
  const status = waiting ? 'Sending your request…' : missed ? 'Lulia hasn’t acknowledged this request. Try again.' : next.snapshot.status;
  if (el('status').textContent !== status) el('status').textContent = status;
  const options = JSON.stringify(next.choices);
  if (options !== optionsKey) {
    optionsKey = options;
    const hasClasses = next.choices.length > 0;
    el('classSetup').hidden = hasClasses;
    el('classPicker').hidden = !hasClasses;
    el('open').hidden = !hasClasses;
    el('class').replaceChildren(new Option('Choose a class', ''));
    next.choices.forEach(c => el('class').add(new Option(c.name + (c.tabId ? ' · tab ' + c.tabId : ''), c.key)));
  }
  el('class').value = next.pair;
  el('pageSafety').hidden = !held;
  el('videoReview').hidden = held || !paired || !next.snapshot.videoReviewPending;
  el('openVideoReview').hidden = el('videoReview').hidden;
  el('pairHelp').textContent = next.connectingClass ? 'Connecting to ' + next.connectingClass + '…' : '';
  const video = paired && !held && !waiting && next.snapshot.worksheetVideo;
  const videoLink = el('worksheetVideo');
  el('videoResult').hidden = !video;
  el('videoLocation').textContent = next.videoIsOpen ? 'Open in your YouTube tab' : 'Watch on YouTube';
  let detail = 'Continue this class conversation in Lulia.';
  if (next.snapshot.worksheetState === 'ready') detail = 'Your worksheet and answer key are in Lulia.';
  else if (next.snapshot.worksheetState === 'delayed') detail = 'Your video is available while you check the worksheet in Lulia.';
  else if (next.snapshot.worksheetState === 'pending') detail = 'You can watch now while Lulia prepares the worksheet.';
  else if (next.snapshot.videoSlidesId) detail = 'Your teaching slides and presenter notes are in Lulia.';
  const choosing = !!video && !working && next.snapshot.videoChoicePending === true;
  el('videoChoices').hidden = !choosing;
  el('openFullResults').classList.toggle('primary',!choosing);
  el('resultDetail').textContent = choosing ? '' : detail;
  const resultKey = video ? JSON.stringify([next.pair,next.snapshot.taskId,video.url]) : '';
  if (video && next.snapshot.videoFound && resultKey !== displayedVideo) {
    requestAnimationFrame(() => {
      const typing = document.activeElement === el('command') && el('command').value.trim();
      if (!typing && displayedVideo === resultKey) el('videoResult').scrollIntoView({block:'nearest'});
    });
  }
  displayedVideo = resultKey;
  if (video) {
    if (el('videoTitle').textContent !== video.title) el('videoTitle').textContent = video.title;
    if (videoLink.textContent !== video.url) videoLink.textContent = video.url;
    if (videoLink.getAttribute('href') !== video.url) videoLink.href = video.url;
  } else {
    el('videoTitle').textContent = '';
    videoLink.textContent = '';
    videoLink.removeAttribute('href');
  }
  if (held) {
    if (el('pageSafety').parentElement!==el('attention')) el('attention').prepend(el('pageSafety'));
    const warn = safety.verdict === 'warn';
    const selectedClass = next.choices.find(c => c.key === next.pair)?.name || 'this class';
    const grade = safety.grade == null || safety.grade === '' ? 'grade unspecified'
      : safety.grade === 'K' ? 'Kindergarten' : 'Grade ' + safety.grade;
    const label = selectedClass.endsWith(' · ' + grade) ? selectedClass : selectedClass + ' · ' + grade;
    el('pageSafetyTitle').textContent = warn ? 'Review this page for your class' : 'Lulia blocked this page';
    el('pageSafetyReason').textContent = safety.reason || 'Lulia stopped work on this page.';
    el('pageSafetyChoices').hidden = !warn || !paired || !safety.nonce;
    el('confirmPageSafety').textContent = 'Use this page for ' + label;
    for (const id of ['conversation','siteWork','resources','practice','provider']) el(id).hidden = true;
    for (const id of ['source','capability','info','problem']) el(id).textContent = '';
    return;
  }
  el('source').textContent = target ? '' : 'Click the Lulia toolbar icon on a teaching site to attach its tab.';
  el('capability').textContent=capabilityForPanel(next.attachment,next.siteCapabilities,next.siteArmed);
  el('conversation').hidden = !paired;
  el('openWorksheet').hidden = !paired || waiting || !next.snapshot.worksheetThreadId;
  el('openWorksheet').textContent = next.snapshot.worksheetState === 'delayed' ? 'Check worksheet in Lulia'
    : next.snapshot.worksheetState === 'pending' ? 'View worksheet progress in Lulia' : 'Open worksheet in Lulia';
  el('retryWorksheet').hidden = !video || (next.snapshot.worksheetState !== 'failed' && !next.snapshot.retryVideoMaterial);
  el('retryWorksheet').textContent = next.snapshot.retryVideoMaterial ? 'Retry with this video' : 'Retry worksheet with this video';
  el('createVideoSlides').hidden = !video || choosing || !next.snapshot.canCreateVideoSlides;
  el('openVideoSlides').hidden = !video || !next.snapshot.videoSlidesId;
  el('openStudentSlides').hidden = !video || !next.snapshot.worksheetAssignmentId;
  const site=next.siteWork;
  const receipt=next.siteReceipt;
  const step = next.practice;
  const stage = step?.stage;
  const focus=site ? 'siteWork' : step ? 'practice' : next.snapshot.videoReviewPending ? 'videoReview'
    : next.preview ? 'resources' : next.providerSteps ? 'provider' : receipt ? 'siteWork' : null;
  // Keep the reading and keyboard order aligned. A regular poll must preserve focus in the active card.
  for (const id of ['siteWork','practice','videoReview','resources','provider']) {
    const target=el(id===focus ? 'attention' : 'tools');
    if (el(id).parentElement!==target) target.append(el(id));
  }
  el('siteWork').hidden=!paired || next.attachment?.mode!=='resource';
  el('workTab').hidden=next.siteArmed || away;
  el('siteStop').hidden=!next.siteArmed && !site;
  el('siteStop').textContent=site ? 'Stop task' : 'Release tab';
  el('stop').hidden=!!site || !next.snapshot.taskId || next.snapshot.worksheetState === 'delayed';
  el('siteChoices').hidden=site?.stage!=='private';
  el('siteReview').hidden=site?.stage!=='review';
  el('sitePolicyLine').textContent=next.sitePolicy?.reason || '';
  el('sitePolicyLink').hidden=!next.sitePolicy?.source;
  if (next.sitePolicy?.source) el('sitePolicyLink').href=next.sitePolicy.source;
  const className=next.choices.find(c=>c.key===next.pair)?.name || '';
  let siteTitle=next.siteArmed ? 'Ready for your command' : 'Work on this tab';
  if (site?.stage==='review') {
    const verb=/^(create|assign|save|update|publish|suggest|add|share|send)\b/i.exec(site.label || '')?.[1]?.toLowerCase();
    siteTitle=verb && site.material ? 'Ready to '+verb+' “'+site.material+'”' : 'Review the change before submission';
  } else if (site?.stage==='private') siteTitle='Choose the recipient or class';
  else if (site?.stage==='sent') siteTitle='Checking for confirmation on the site';
  else if (site?.opening) siteTitle='Opening “'+site.opening+'”';
  else if (site) siteTitle='Checking the next teaching control';
  else if (receipt) siteTitle=({verified:'The site confirmed the change',uncertain:'The change is unconfirmed',
    blocked:'The site task could not continue',complete:'Site review complete',stopped:'Site work stopped'})[receipt.status];
  else if (next.siteCapabilities?.read===false) siteTitle='Use this teaching site directly';
  el('siteTitle').textContent=siteTitle;
  const evidence=receipt ? [receipt.detail,receipt.evidence].filter(Boolean).join(' ') : '';
  el('siteEvidence').textContent=evidence;
  const trail=site?.trail || receipt?.trail || [];
  const tk=JSON.stringify(trail);
  if (tk!==trailKey) {
    trailKey=tk;
    el('siteTrail').replaceChildren(...trail.map(caption=>{const row=document.createElement('li'); row.textContent=caption; return row;}));
  }
  el('siteTrail').hidden=!trail.length;
  const siteScope=JSON.stringify([scope,site?.stage,site?.nonce]);
  if (siteKey!==siteScope) {
    siteKey=siteScope;
    el('sitePrivate').replaceChildren(new Option('Choose…',''),...(site?.options || []).map((o,i)=>new Option(o,String(i))));
    el('siteChoiceLabel').textContent=site?.label || 'Choose on this site';
    el('siteSummary').textContent=site?.stage==='review' ? site.label+' on '+next.attachment.host+' · '+className : '';
    el('siteFields').replaceChildren(...(site?.fields || []).map(f=>{ const li=document.createElement('li'); li.textContent=f; return li; }));
  }
  el('resources').hidden = !paired || next.attachment?.mode !== 'resource';
  el('practice').hidden = !paired || !next.snapshot.taskId || next.attachment?.mode !== 'resource';
  el('practiceTitle').textContent=stage==='review' ? 'Ready to '+(step.verb==='Suggest' ? 'suggest' : 'assign')+' “'+step.activity+'”'
    : stage==='choose' ? 'Choose a student and practice' : stage==='sent' ? (step.reported==='uncertain' ? 'Assignment unconfirmed' : 'Checking the assignment list') : 'Assign practice';
  el('practiceEvidence').textContent=stage==='sent' ? (step.reported==='uncertain' ?
    'Check the teaching site before trying another assignment.' : 'Lulia is looking for the student and activity you approved.') : '';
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
    el('practiceSummary').textContent = stage === 'review' ? step.verb + ' “' + step.activity + '” to ' + step.student +
      ' on ' + next.attachment.host + '. Lulia follow-up will use ' + className + '.' : '';
    el('confirmPractice').textContent = step?.verb === 'Suggest' ? 'Confirm suggestion' : 'Confirm assignment';
  }
  el('provider').hidden = !['fixture','export'].includes(next.attachment?.mode);
  const provider = next.attachment?.provider === 'ixl' ? 'IXL' : next.attachment?.provider === 'quill' ? 'Quill' : 'Report';
  const fixture = next.attachment?.mode === 'fixture';
  const quillTab = next.attachment?.provider === 'quill' && next.attachment.mode === 'export';
  el('quillNavigation').hidden = !paired || !quillTab;
  const guide = next.providerSteps;
  el('providerSteps').hidden = !guide;
  el('providerPractice').textContent = guide?.practiceRef || '';
  el('providerTitle').textContent = fixture ? 'Fictional report fixture' : quillTab ? 'Quill' : provider + ' report';
  if (guide) {
    el('providerTitle').textContent = provider + ' practice';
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
  el('report').hidden = !fixture || !paired;
  el('import').hidden = next.attachment?.mode !== 'export' || !paired;
  el('import').textContent = provider === 'IXL' && next.snapshot.classGrowthAvailable ? 'Import IXL Score Grid' : 'Review an export in Lulia';
  el('growthSaved').hidden = !paired || provider !== 'IXL' || !next.snapshot.growthReportId;
  el('openGrowthReport').onclick = () => act('openGrowthReport',{reportId:next.snapshot.growthReportId});
  el('guide').hidden = next.attachment?.mode !== 'export';
  el('guide').textContent = quillTab ? 'Export instructions (Quill Premium)' : 'How to download from IXL';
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
  progress.hidden = !!site || (!working && !status);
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
  el('info').textContent = site || next.info===receipt?.detail || next.info===next.sitePolicy?.reason ? '' : next.info || '';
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
    if (type === 'command' && !response.commandSent) submitting = null;
    render(response);
    return true;
  } catch (error) {
    el(type==='attachFocused' || type==='returnAttached' ? 'focusHelp' : 'problem').textContent = error.message;
    return false;
  }
}

el('open').onclick = () => act('open');
el('loadClasses').onclick = el('open').onclick;
el('attachFocused').onclick = () => act('attachFocused',{activeId:state?.focus?.activeId});
el('returnAttached').onclick = () => act('returnAttached');
el('markGroup').onchange = async event => {
  const enabled = event.target.checked;
  try {
    if (enabled && !await chrome.permissions.request({permissions:['tabGroups']})) {
      el('markGroup').checked=false; return;
    }
    if (!await act('markGroup',{enabled})) el('markGroup').checked=!!state?.focus?.grouped;
  } catch { el('markGroup').checked=false; }
};
el('openVideoReview').onclick = () => act('openVideoReview');
el('confirmPageSafety').onclick = () => {
  if (state?.pageSafety?.verdict === 'warn') void act('confirmPageSafety',{nonce:state.pageSafety.nonce,confirmed:true});
};
el('cancelPageSafety').onclick = () => {
  if (state?.pageSafety?.verdict === 'warn') void act('cancelPageSafety',{nonce:state.pageSafety.nonce});
};
el('openFullResults').onclick = () => act('openFullResults');
el('openWorksheet').onclick = () => act('openWorksheet');
el('class').onchange = event => act('pair',{key:event.target.value});
el('stop').onclick = () => { submitting = null; void act('stop'); };
el('retryWorksheet').onclick = () => act(state?.snapshot.retryVideoMaterial ? 'retryVideoMaterial' : 'retryWorksheet');
el('videoChoices').onclick = event => {
  const choice = event.target.closest('button')?.dataset.videoChoice;
  if (choice && state?.snapshot.videoChoicePending) {
    void submitTask('chooseVideo',{choice,videoUrl:state.snapshot.worksheetVideo.url});
  }
};
el('createVideoSlides').onclick = () => submitTask('createVideoSlides');
el('openVideoSlides').onclick = () => act('openVideoSlides');
el('openStudentSlides').onclick = () => act('openStudentSlides');
el('workTab').onclick=()=>act('workTab');
el('siteStop').onclick=()=>act('siteStop');
el('siteConfirm').onclick=()=>act('siteConfirm',{nonce:state.siteWork?.nonce,confirmed:true});
el('siteChoices').onsubmit=e=>{
  e.preventDefault();
  if (el('sitePrivate').value!=='') void act('siteChoose',{nonce:state.siteWork?.nonce,index:Number(el('sitePrivate').value)});
};
el('report').onclick = () => act('report');
el('quillDiagnostics').onclick = () => act('quillNavigate', {destination:'diagnostics'});
el('quillActivities').onclick = () => act('quillNavigate', {destination:'activities'});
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
async function submitTask(type, data = {}) {
  if (!state || el('ask').querySelector('button.primary').disabled) return false;
  submitting = {pair:state.pair,taskId:state.snapshot.taskId,until:Date.now()+10000,
    choiceUrl:state.snapshot.videoChoicePending && state.snapshot.worksheetVideo?.url};
  render(state);
  el('taskProgress').scrollIntoView({block:'nearest'});
  if (await act(type,data)) return true;
  submitting = null;
  render(state);
  return false;
}
el('ask').onsubmit = async e => {
  e.preventDefault();
  if (dojo.handles(el('command').value)) {
    const command=el('command').value;
    el('command').value='';
    await dojo.start(command); return;
  }
  if (optionC.start(el('command').value)) {el('command').value='';return;}
  if (await submitTask('command',{text:el('command').value})) el('command').value = '';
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
chrome.tabs.onActivated.addListener(event=>{ if (event.windowId===windowId) void act('state'); });
