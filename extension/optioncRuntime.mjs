import {optioncPage} from './optioncPage.mjs';
import {gradePreview} from './optioncGrades.mjs';
import {siteIndicator} from './sitePage.mjs';
import {assertWorkingTarget} from './tabTarget.mjs';

export async function optioncRuntime(api,state,client,scratch,msg) {
  const a=state.attached, id=msg.operationId;
  if (!a || a.provider!=='optionc' || a.origin!=='https://nextgensms.optionc.com' ||
      !client || client.key!==state.pair || !/^[0-9a-f-]{36}$/i.test(id || ''))
    throw new Error('Reconnect the OptionC tab and select your class.');
  const scope={windowId:client.windowId,tabId:a.tabId,origin:a.origin,attachmentId:a.id,pair:state.pair};
  const guard=()=>assertWorkingTarget(api,scope);
  const target={tabId:a.tabId,frameIds:[0]};
  async function run(action,data,documentId) {
    await guard();
    if (scratch.optioncStopped===id) throw new Error('This OptionC task was stopped.');
    const documentTarget=documentId ? {tabId:a.tabId,documentIds:[documentId]} : target;
    const [result]=await api.scripting.executeScript({target:documentTarget,func:optioncPage,args:[a.origin,action,data]});
    if (documentId && result?.documentId!==documentId) throw new Error('The OptionC document changed. Review its links again.');
    if (!result?.documentId || result.result?.error || !result.result) throw new Error(result?.result?.error || 'The OptionC page is unavailable.');
    return {...result.result,documentId:result.documentId};
  }
  async function working(on) {
    if (on) await guard();
    scratch.optioncWorking=on ? id : null;
    await api.scripting.executeScript({target,func:siteIndicator,args:[a.origin,id,on]}).catch(()=>{});
  }
  async function gradebookUrl() {
    const url=new URL((await api.tabs.get(a.tabId)).url);
    if (url.origin!==a.origin || /(?:^|[/?&=])(?:save|submit|create|add|new|remove|delete|update)(?:[/?&=.]|$)/i.test(url.pathname+url.search))
      throw new Error('Open the saved gradebook page before reviewing grades.');
    return url.href;
  }
  if (['stop','idle','finish','resume','preview'].includes(msg.op)) delete scratch.optioncNavigation;
  if (msg.op==='stop') {
    scratch.optioncStopped=id; delete scratch.optioncPermit; delete scratch.optioncPreview;
    await working(false); return {ok:true};
  }
  if (msg.op==='idle') { await working(false); return {ok:true}; }
  if (msg.op==='finish') {
    if(scratch.optioncPreview?.id===id) {delete scratch.optioncPermit;delete scratch.optioncPreview;}
    await working(false);return {ok:true};
  }
  if (msg.op==='resume') {
    delete scratch.optioncStopped; delete scratch.optioncPermit; delete scratch.optioncPreview;
    return {ok:true};
  }
  const source=scratch.optioncSource;
  if (!source || source.operationId!==id || source.assignmentId!==msg.assignmentId || source.revision!==msg.revision)
    throw new Error('Find the approved Lulia scores again.');
  const requested={section:msg.section || source.section || source.className, term:msg.term || '',title:source.title};
  if (msg.op==='observe' || msg.op==='navigate') {
    const navigationScope=JSON.stringify([id,a.id,state.pair,source.assignmentId,source.revision,requested]);
    const dynamic=msg.op==='navigate' && /^link_[a-f0-9]{16}$/.test(msg.kind);
    if (dynamic) {
      const seen=scratch.optioncNavigation;
      if (!seen || seen.scope!==navigationScope || seen.documentId!==msg.documentId || !seen.kinds.includes(msg.kind))
        throw new Error('Review the current OptionC navigation links first.');
    } else if (msg.op==='navigate' && !['classes','section','gradebook','term','assignment','addAssignment'].includes(msg.kind)) {
      throw new Error('Unknown OptionC navigation action.');
    }
    delete scratch.optioncNavigation;
    await working(true);
    const result=await run(msg.op,{...requested,kind:msg.kind},dynamic ? msg.documentId : undefined);
    if (msg.op==='observe') scratch.optioncNavigation={scope:navigationScope,documentId:result.documentId,
      kinds:(result.navigationLinks || []).map(link=>link.kind)};
    if (result.missing) scratch.optioncRoster={scope:JSON.stringify([id,a.id,state.pair,requested]),rows:result.rows,url:await gradebookUrl()};
    // Personal rows are reconciled in the worker. Only the preview needs to show them to the teacher.
    delete result.rows;
    return {ok:true,...result};
  }
  if (msg.op==='preview') {
    delete scratch.optioncPermit;
    const page=await run('observe',requested);
    if (requested.section!==page.context.section || requested.term!==page.context.term || !requested.term)
      throw new Error('Choose the OptionC class and grading period.');
    const points=page.grid ? page.points : source.points;
    if (!(points>0)) throw new Error('The approved papers need the same positive point total to create an assignment.');
    let destination=page, create=null;
    if (!page.grid) {
      if (!page.form || scratch.optioncRoster?.scope!==JSON.stringify([id,a.id,state.pair,requested]))
        throw new Error('Open the assignment or its new-assignment form from the class gradebook.');
      if (!page.form.categories.includes(msg.category) || page.form.extra.some(field=>field.required && !msg.extra?.[field.name]))
        throw new Error('Choose the required assignment settings.');
      create={category:msg.category,extra:msg.extra || {}};
      destination={points,rows:scratch.optioncRoster.rows.map(row=>({...row,before:'',editable:true}))};
    }
    const rows=gradePreview(source,destination);
    const nonce=crypto.randomUUID();
    const destinationKey=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',
      new TextEncoder().encode(JSON.stringify([a.origin,requested.section,requested.term,requested.title,points])))),
      byte=>byte.toString(16).padStart(2,'0')).join('');
    scratch.optioncPreview={id,nonce,attachmentId:a.id,pair:state.pair,revision:source.revision,assignmentId:source.assignmentId,
      requested,points,create,rows,destinationKey,documentId:page.documentId,verifyUrl:create ? scratch.optioncRoster.url:await gradebookUrl(),
      attempted:new Set(),expiresAt:Date.now()+300000};
    await working(false);
    return {ok:true,rows,nonce,points,create,destinationKey};
  }
  const batch=scratch.optioncPreview, permit=scratch.optioncPermit;
  if (!permit || !batch || batch.id!==id || msg.nonce!==batch.nonce || batch.pair!==state.pair ||
    permit.attachmentId!==a.id || permit.pair!==state.pair || permit.taskId!==id || permit.revision!==source.revision ||
    permit.assignmentId!==source.assignmentId || permit.nonce!==batch.nonce || batch.revision!==source.revision ||
    batch.attachmentId!==a.id || batch.expiresAt<Date.now() || permit.expiresAt<Date.now())
    throw new Error('Review the current batch before approving OptionC changes.');
  if (msg.op==='reload') {
    for (let i=0;i<40;i++) {
      const live=await api.tabs.get(a.tabId);
      if (live.status!=='loading' && (!live.pendingUrl || live.pendingUrl===live.url)) break;
      await new Promise(resolve=>setTimeout(resolve,200));
    }
  }
  await working(true);
  if (msg.op==='reload') {
    await guard();
    const previous=batch.documentId;
    // An HTML grade form may have returned a POST document. Open the observed
    // gradebook address with GET rather than reloading and replaying that POST.
    await api.tabs.update(a.tabId,{url:batch.verifyUrl});
    let selected=false;
    for (let i=0;i<40;i++) {
      await new Promise(resolve=>setTimeout(resolve,200));
      const tab=await api.tabs.get(a.tabId);
      if (tab.status==='complete' && (!tab.pendingUrl || tab.pendingUrl===tab.url)) {
        await guard();
        const result=await run('observe',batch.requested);
        if (result.documentId===previous) continue;
        if (!result.grid && !selected && result.controls.includes('assignment') &&
          result.context.section===batch.requested.section && result.context.term===batch.requested.term) {
          await run('navigate',{...batch.requested,kind:'assignment'},result.documentId); selected=true;
        }
        if (!result.grid) continue;
        if (result.context.section!==batch.requested.section || result.context.term!==batch.requested.term || result.points!==batch.points)
          throw new Error('The saved destination changed. Review OptionC before continuing.');
        batch.documentId=result.documentId;
        const current=gradePreview(source,result);
        return {ok:true,statuses:current.map(row=>({studentId:row.studentId,verified:row.action==='unchanged'}))};
      }
    }
    throw new Error('OptionC has not shown the saved assignment. Check it before resuming.');
  }
  const page=await run('observe',batch.requested);
  if (page.context.section!==batch.requested.section || page.context.term!==batch.requested.term || page.documentId!==batch.documentId)
    throw new Error('The gradebook page changed. Review the current entries.');
  if (msg.op==='create') {
    if (!page.form || !batch.create || batch.attempted.has('create') || page.grid) throw new Error('Check OptionC for the assignment before trying again.');
    batch.attempted.add('create');
    await run('create',{...batch.requested,...batch.create,points:batch.points},page.documentId); return {ok:true};
  }
  if (msg.op==='write') {
    const row=batch.rows.find(row=>row.studentId===msg.studentId);
    if (!page.grid || page.points!==batch.points || !row || !['enter','replace'].includes(row.action) || batch.attempted.has(row.studentId))
      throw new Error('Review this student’s current score before entering it.');
    const current=gradePreview(source,page).find(item=>item.studentId===row.studentId);
    if (current?.action!==row.action || current.before!==row.before || current.targetName!==row.targetName)
      throw new Error('A grade changed after approval. Review the current scores.');
    batch.attempted.add(row.studentId);
    await run('write',{...batch.requested,points:batch.points,name:row.targetName,before:row.before,earned:row.earned},page.documentId);
    return {ok:true};
  }
  throw new Error('Unsupported OptionC action.');
}
