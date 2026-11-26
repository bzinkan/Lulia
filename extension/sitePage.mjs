// Injected into Chrome's isolated world in the toolbar-attached main document.
// A model ref binds to a DOM object here. Selectors, field values and personal options never leave for the planner.
export async function sitePage(origin, mode, data, fingerprint) {
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  let dispatched=mode==='commit' && globalThis.__luliaSiteWork?.id===data.sessionId && globalThis.__luliaSiteWork?.dispatched===true;
  const fail = error => mode==='commit' ? dispatched ? {possiblySent:true} : {unsent:true} : {error};
  if (location.origin !== origin || window !== window.top) return fail('The teaching tab changed.');
  const clean = str => String(str || '').replace(/\s+/g,' ').trim();
  const visible = el => el.isConnected && !el.closest('[hidden],[inert],[aria-hidden="true"]') &&
    el.getClientRects().length && getComputedStyle(el).visibility === 'visible' && getComputedStyle(el).opacity !== '0';
  const privateArea = 'table,[role="grid"],[role="table"],[data-private],[data-student-id],[data-user-id],[autocomplete="current-password"]';
  const personal = /\b(?:students?|learners?|recipients?|participants?|members?|pupils?|class(?:es|rooms?)?|groups?|rosters?|assignees?|people|person|accounts?|teacher name)\b/i;
  const instructional = /\b(?:skills?|activities|activity|topics?|subjects?|grade level|difficulty|standards?|practice|lessons?|sort|category|units?|resources?|language|format|level|duration|types?)\b/i;
  const secret = /password|credit.?card|security.?code|payment|bank|token|api.?key|otp|verification code|address|phone|email|social security|date of birth/i;
  const identifier = /[\w.+-]+@[\w.-]+\.\w+|\b\d{3}-\d{2}-\d{4}\b|\b(?:student|learner)\s*(?:ID|#)\s*[:#]?\s*\d+/i;
  const restricted = /\/(?:login|logout|account|users?|profiles?|people|students?|learners?|rosters?|participants?|gradebook|grades?|submissions?)(?:[/.]|$)/i;
  const unsafe = /(?:^|[^a-z])(?:delete|remove|unenrol|sign.?out|log.?out|checkout|purchase|pay|impersonate|credential|withdraw|token|sesskey)(?:[^a-z]|$)/i;
  const mutation = /\b(save|assign|submit|publish|send|archive|register|enroll|add|create|update|complete|suggest|bookmark|favorite|share|post|confirm)\b/i;
  function urlFor(value) {
    try {
      const u = new URL(value,location.href);
      if (fingerprint && !globalThis.__luliaSchoolSafety?.permitsURL(u.href)) return null;
      return u.origin === origin && !u.username && !u.password && !restricted.test(u.pathname) && !unsafe.test(u.href) ? u : null;
    } catch { return null; }
  }
  function label(el) {
    const named = el.getAttribute('aria-label') ||
      (el.getAttribute('aria-labelledby') || '').split(/\s+/).map(id => document.getElementById(id)?.innerText || '').join(' ').trim();
    if (named) return clean(named);
    if (el.labels?.length) {
      return clean([...el.labels].map(l => {
        const copy = l.cloneNode(true);
        copy.querySelectorAll('input,select,button,textarea').forEach(n => n.remove());
        return copy.textContent;
      }).join(' '));
    }
    if (el.tagName === 'INPUT') return clean(el.type === 'submit' || el.type === 'button' ? el.value : el.placeholder);
    if (['SELECT','TEXTAREA'].includes(el.tagName)) return clean(el.getAttribute('placeholder') || el.name?.replace(/[_-]/g,' '));
    return clean(el.innerText || el.title);
  }
  function safeForm(el) {
    const form = el.form;
    return !form || (urlFor(el.getAttribute('formaction') || form.action) &&
      !form.querySelector('input[type=password],input[type=file],input[type=email],input[autocomplete^="cc-"]') &&
      ![...form.elements].some(input => secret.test(input.name || '')));
  }
  function ordinaryLink(el,name) {
    const link=urlFor(el.href);
    if (!link) return false;
    if (!link.search && /\/(?:new|create|edit)\/?$/i.test(link.pathname)) return true;
    return !mutation.test(name) && !/[/?&](?:assign|save|publish|update|submit|confirm|add|create)(?:[/=&?.]|$)/i.test(link.href);
  }
  const togglesView = (el,name) => !el.form && !mutation.test(name) &&
    (el.getAttribute('role')==='tab' || el.getAttribute('aria-expanded')!==null);
  function pagination(el,name) {
    if (!el.matches('button,[role=button]') || (el.form && el.type!=='button') || mutation.test(name)) return false;
    const text=clean(name).replace(/^[‹«←]\s*|\s*[›»→]$/g,'');
    if (/^(?:go to (?:the )?)?(?:next|prev(?:ious)?|first|last) page$/i.test(text) || /^page (?:forward|back)$/i.test(text)) return true;
    const nav=el.closest('nav,[role=navigation],.pagination,.paginator,[aria-label*="pagination" i]');
    return !!nav && /^(?:next|prev(?:ious)?|first|last)$/i.test(text) &&
      (/pag(?:e|in)/i.test(nav.getAttribute('aria-label') || nav.className || '') || !!nav.querySelector('[aria-current=page]'));
  }
  function pageSignature() {
    const scope=document.querySelector('main,[role=main],#region-main') || document.body;
    const marks=[location.href];
    for (const el of scope.querySelectorAll('[aria-current],a[href],button,article h2,h1,h2,h3,p,li')) {
      if (marks.length>100) break;
      if (!visible(el) || el.closest(privateArea+',form') || el.querySelector('form,input,textarea,select,table')) continue;
      marks.push([el.tagName,clean(el.innerText).slice(0,130),el.getAttribute('aria-current'),el.getAttribute('href'),el.disabled===true]);
    }
    // Only compared in this document. None of these marks become model input.
    return JSON.stringify(marks);
  }
  function inspect(el) {
    if (!visible(el) || el.matches(':disabled,[aria-disabled=true]') || el.closest(privateArea) || !safeForm(el)) return null;
    const name = label(el);
    if (!name || name.length > 120 || identifier.test(name) || secret.test(name) || unsafe.test(name)) return null;
    const type = (el.type || '').toLowerCase();
    if (['password','email','hidden','file','tel','number','url'].includes(type) || secret.test(el.name || '')) return null;
    let kind;
    if (el.matches('a[href]')) {
      if (el.hasAttribute('download') || !urlFor(el.href)) return null;
      kind='link';
    } else if (el.tagName === 'SELECT') { if (el.multiple) return null; kind='select'; }
    else if (['checkbox','radio'].includes(type)) kind='choice';
    else if (['search','text','date','time'].includes(type) || el.tagName === 'TEXTAREA') {
      if (el.readOnly || personal.test(name)) return null;
      kind = (type==='search' || /\b(search|find|filter)\b/i.test(name)) ? 'search' : 'text';
    } else if (el.matches('button,[role=button],[role=tab],input[type=submit],input[type=button]')) kind='button';
    else return null;
    const context=clean([name,el.name?.replace(/[_-]/g,' '),el.closest('fieldset')?.querySelector('legend')?.innerText].filter(Boolean).join(' '));
    const priv = ['select','choice'].includes(kind) && (personal.test(context) || !instructional.test(context));
    if (personal.test(context) && /\b(name|id|profile)\b/i.test(context) && !priv) return null;
    if (kind==='text' && /\b(name|phone|user|identity|login|student|learner)\b/i.test(context)) return null;
    const recipient=priv && /\b(?:students?|learners?|recipients?|assignees?|pupils?)\b/i.test(context) &&
      !/\b(?:groups?|classes|classroom)\b/i.test(context);
    const classChoice=priv && kind==='select' && /\b(?:class(?:es|rooms?)?|course sections?|sections?)\b/i.test(context) &&
      !/\b(?:students?|learners?|pupils?|individuals?|people|participants?)\b/i.test(context);
    return {kind,label:priv ? 'Choose recipient or class privately' : name,localLabel:name,priv,recipient,classChoice};
  }
  const success = /\b(assigned|saved|published|created|updated|submitted|added|bookmarked|sent|completed|suggested|shared)\b/i;
  const negative = /\b(?:not|never|unsuccessful|error|failed|failure|unable|invalid|couldn.t|could not|cannot|pending|please|will be)\b/i;
  function notices() {
    return [...document.querySelectorAll('[role=status],[role=alert],[aria-live],.alert-success,.notice-success,.success,.notification-success,main h1,main h2')]
      .filter(visible).map(el => clean(el.innerText).slice(0,400)).filter(s => success.test(s) && !negative.test(s)).slice(0,12);
  }
  // A generic success banner proves no recipient or material. Compare the
  // reviewed cohort to the provider's own assignment list, also after reload.
  const canon=s=>clean(s).normalize('NFKC').toLowerCase();
  async function hash(parts) {
    const bytes=new TextEncoder().encode(JSON.stringify([data.sessionId,origin,...parts]));
    return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
  }
  const materialColumn=/^(?:activity|assignment|lesson|practice|resource|skill|worksheet|material)(?: (?:name|title))?$|^title$/i;
  const recipientColumn=/^(?:assigned to|recipients?|classes|class|sections?|students?|learners?|groups?|audience|assignees?|course sections?)$/i;
  function listRows(){
    const found=[];
    for(const table of document.querySelectorAll('table,[role=table],[role=grid]')){
      if(!visible(table) || table.closest('form,dialog,[role=dialog],[aria-busy=true]'))continue;
      const group=table.closest('section,[role=region],main');
      const heading=table.caption?.innerText || table.getAttribute('aria-label') ||
        document.getElementById(table.getAttribute('aria-labelledby'))?.innerText || group?.getAttribute('aria-label') ||
        group?.querySelector('h1,h2,h3')?.innerText;
      if(!/^(?:(?:my|class|current|saved|posted|published|active) )?(?:assignments|assigned (?:work|assignments|activities|resources|lessons))$/i.test(clean(heading)))continue;
      const rows=[...(table.rows || table.querySelectorAll('[role=row]'))].filter(r=>r.closest('table,[role=table],[role=grid]')===table && visible(r));
      const header=rows.find(r=>r.querySelector('th,[role=columnheader]'));
      if(!header)continue;
      const columns=[...(header.cells || header.querySelectorAll('[role=columnheader]'))].map(cell=>clean(cell.innerText));
      const a=columns.findIndex(name=>materialColumn.test(name)), b=columns.findIndex(name=>recipientColumn.test(name));
      if(a<0 || b<0 || columns.filter(name=>materialColumn.test(name)).length!==1 || columns.filter(name=>recipientColumn.test(name)).length!==1)continue;
      if(table.getAttribute('aria-rowcount') && Number(table.getAttribute('aria-rowcount'))>rows.length)return null;
      const records=[];
      for(const tr of rows.filter(row=>row!==header)){
        const cells=[...(tr.cells || tr.querySelectorAll('[role=cell],[role=gridcell]'))];
        if(cells.length===1 && /^no (?:assigned work|assignments|results)(?: yet| found)?[.!]?$/i.test(clean(cells[0].innerText)))continue;
        if(cells.length!==columns.length || cells.some(cell=>cell.rowSpan>1 || cell.colSpan>1) || tr.querySelector('input,select,textarea'))return null;
        const parts=[...cells[b].querySelectorAll('li')].filter(visible);
        const targets=(parts.length ? parts.map(p=>canon(p.innerText)):[canon(cells[b].innerText)]).filter(Boolean);
        const title=canon(cells[a].innerText);
        if(!title || !targets.length || targets.length>128)return null;
        records.push({title,targets});
        if(records.length>512)return null;
      }
      found.push(records);
    }
    return found.length===1 ? found[0] : null;
  }
  async function seenTargets(material) {
    const records=listRows();
    if(!records)return null;
    const matches=[];
    for(const row of records){
      if(await hash(['material',row.title])===material){
        for(const person of row.targets)matches.push(await hash(['recipient',material,person]));
      }
    }
    return matches.sort();
  }
  function difference(after,before){
    const remaining=[...after];
    for(const old of before){
      const index=remaining.indexOf(old);
      if(index<0)return null;
      remaining.splice(index,1);
    }
    return remaining.sort();
  }
  if (mode === 'readback') {
    if (data.assignment || data.expected?.includes('assigned')){
      const proof=data.assignment;
      if(!proof || proof.version!==1 || !Array.isArray(proof.before) || !Array.isArray(proof.targets) || !proof.targets.length ||
         proof.targets.length>128 || proof.before.length>512 || ![proof.material,...proof.before,...proof.targets].every(s=>typeof s==='string' && /^[0-9a-f]{64}$/.test(s)))return {verified:false};
      const after=await seenTargets(proof.material), added=after && difference(after,proof.before);
      return added && JSON.stringify(added)===JSON.stringify([...proof.targets].sort()) ?
        {verified:true,assignment:true,signal:'assigned'}:{verified:false};
    }
    if (globalThis.__luliaSiteWork?.id!==data.sessionId && document.referrer!==data.fromURL) return {verified:false};
    const baseline = globalThis.__luliaSiteWork?.submissionBaseline || data.baseline || [];
    const fresh = notices().filter(s => !baseline.includes(s));
    const signal=(data.expected || []).find(word=>fresh.some(s=>s.toLowerCase().includes(word)));
    return signal ? {verified:true,signal} : {verified:false};
  }
  let state = globalThis.__luliaSiteWork;
  const capabilitiesOnly=mode==='capabilities';
  if (!capabilitiesOnly && (!state || state.id !== data.sessionId)) {
    if (mode !== 'observe') return fail('This document changed. Inspect the page again.');
    state = {id:data.sessionId,staged:new Map()};
    globalThis.__luliaSiteWork=state;
  }
  if (mode === 'observe' || capabilitiesOnly) {
    if (!capabilitiesOnly) { state.revision = data.revision; state.refs = new Map(); }
    const controls = [], readOnlyRefs=[], selector='a[href],button,select,input,textarea,[role=tab],[role=button]';
    const available={browse:false,search:false,change:false};
    let recognized=0;
    const main=document.querySelector('main,[role=main],#region-main') || document.body;
    const elements=new Set([...main.querySelectorAll(selector),...document.querySelectorAll(selector)]);
    for (const el of elements) {
      if (recognized >= 32) break;
      const info = inspect(el);
      if (!info) continue;
      const ref = 'c' + (++recognized);
      const browse=(info.kind==='link' && ordinaryLink(el,info.localLabel)) ||
        (info.kind==='button' && (togglesView(el,info.localLabel) || pagination(el,info.localLabel)));
      const search=['select','search'].includes(info.kind) && !info.priv && !!getSearch(el,'');
      if (browse) available.browse=true;
      if (search) available.search=true;
      if ((info.kind==='link' || info.kind==='button') && !browse && mutation.test(info.localLabel) &&
          (!el.target || el.target==='_self') && (!el.formTarget || el.formTarget==='_self') &&
          (!el.form?.target || el.form.target==='_self')) available.change=true;
      if (capabilitiesOnly) continue;
      const entry = {...info,el,href:info.kind==='link' ? el.href : null,options:[]};
      const control = {ref,kind:info.kind,label:info.label.slice(0,100)};
      if (info.kind === 'select') {
        const enabled=[...el.options].filter(o => !o.disabled && !o.hidden && !o.parentElement?.disabled && o.value && o.label);
        entry.options = enabled.slice(0,128); entry.completeOptions=entry.options.length===enabled.length;
        if (!info.priv) control.options = entry.options.slice(0,32).map((o,i) => ({ref:'o'+(i+1),label:clean(o.label).slice(0,100)}))
          .filter(o => !identifier.test(o.label) && !secret.test(o.label));
      }
      state.refs.set(ref,entry);
      controls.push(control);
      if (browse || search) readOnlyRefs.push(ref);
    }
    if (capabilitiesOnly) return {available};
    const snippets=[];
    for (const el of main.querySelectorAll('p,dt,h2,h3,[aria-label="Learning objective" i],[aria-label="Learning objectives" i]')) {
      if (!visible(el) || el.closest(privateArea+',form,[contenteditable]') || el.querySelector('form,table,input,textarea,select')) continue;
      const content=clean(el.innerText);
      const name=el.getAttribute('aria-label') || '';
      let value='';
      if (/^learning objectives?\s*[:-]\s+\S/i.test(content)) value=content;
      else if (/^learning objectives?$/i.test(name)) value=content;
      else if (/^learning objectives?:?$/i.test(content)) {
        const body=el.nextElementSibling;
        if (body && body.matches('dd,p,ul') && visible(body) && !body.querySelector('input,textarea,select,table,form')) value=clean(body.innerText);
      }
      if (value && value.length<=350 && !identifier.test(value) && !secret.test(value) &&
          !/\b(?:student\s*(?:name|id|#|:)|learner\s*(?:name|id|#|:)|participants?|gradebook|roster|score\s*:|my name|diagnosis)\b/i.test(value)) snippets.push(value);
      if (snippets.length===2) break;
    }
    return {controls,readOnlyRefs,available,...(snippets.length ? {evidence:snippets.join(' ').slice(0,750)} : {})};
  }
  if (state.revision !== data.revision) return fail('The reviewed page has changed.');
  const action = data.action || {}, entry = state.refs.get(action.ref);
  if (!entry) return fail('That control is no longer available.');
  const {el,kind} = entry;
  const fresh = inspect(el);
  if (!fresh || fresh.kind !== kind || fresh.localLabel !== entry.localLabel || (entry.href && el.href !== entry.href)) return fail('The control changed. Inspect the page again.');
  if (mode==='turnPage') {
    if (action.kind!=='click' || !pagination(el,entry.localLabel) || state.staged.size) return fail('Review the current page before continuing.');
    const before=pageSignature();
    el.click();
    // A full-page navigation replaces the document; the worker observes tabs.onUpdated in that case.
    let last=null;
    for (let i=0;i<20;i++) {
      await new Promise(resolve=>setTimeout(resolve,150));
      if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {changed:true,url:location.href};
      const now=pageSignature();
      if (now!==before && now===last && !document.querySelector('main[aria-busy=true],[role=main][aria-busy=true]')) return {changed:true,url:location.href};
      last=now;
    }
    return {changed:false};
  }
  function getSearch(el,value) {
    if (!el.form || el.form.method.toLowerCase() !== 'get' || !el.name || !urlFor(el.form.action) ||
        /[/?&](?:assign|save|publish|update|submit|confirm|remove)(?:[/=&?.]|$)/i.test(el.form.action)) return null;
    const dest = urlFor(el.form.action);
    for (const field of el.form.elements) {
      if (!field.name || field.disabled || ['submit','button'].includes(field.type)) continue;
      if (field === el) dest.searchParams.set(field.name,value);
      else if (field.type === 'hidden' || !visible(field) || personal.test(label(field)) || secret.test(field.name)) return null;
      else if (field.tagName === 'SELECT') dest.searchParams.set(field.name,field.value);
      else if (field.value) return null;
    }
    return dest.href;
  }
  function destination() {
    return JSON.stringify([location.href,el.href,el.target,el.form?.action,el.getAttribute('formaction'),
      el.form?.method,el.getAttribute('formmethod'),el.form?.target,el.formTarget,el.name,el.value]);
  }
  function reviewedForm(withStaged) {
    const fields=[], values=[];
    const radioGroups=new Map();
    if (withStaged) for (const [field] of state.staged) {
      if (field.type==='radio' && field.name) radioGroups.set(field.name,field);
    }
    for (const field of el.form?.elements || []) {
      if (!visible(field) || field.disabled || field.matches(':disabled')) continue;
      const staged=withStaged ? state.staged.get(field) : null;
      const name=label(field) || field.name || 'Selection';
      let value, display;
      if (field.tagName==='SELECT') {
        const selected=staged?.option ? [staged.option] : [...field.selectedOptions];
        value=selected.map(option=>[option.value,clean(option.label)]);
        display=value.map(option=>option[1]).join(', ');
      } else if (['radio','checkbox'].includes(field.type)) {
        const checked=field.type==='radio' && radioGroups.has(field.name) ? radioGroups.get(field.name)===field :
          staged ? staged.value : field.checked;
        if (!checked) continue;
        value=field.value; display='Selected';
      } else if (['text','search','date','time','textarea','number','range','datetime-local'].includes(field.type)) {
        value=staged ? staged.value : field.value;
        if (!value) continue;
        display=value;
      } else continue;
      fields.push(name+': '+display);
      values.push([field.type,field.name,name,value]);
    }
    return {fields,fingerprint:JSON.stringify(values)};
  }
  function instructionalMaterial() {
    // Only use a field explicitly staged from a planner-visible instructional control.
    const privateLabels=[];
    for (const field of el.form?.elements || []) {
      const fieldLabel=label(field);
      const context=[fieldLabel,field.name,field.closest('fieldset')?.querySelector('legend')?.innerText].join(' ');
      if (!personal.test(context) && (instructional.test(context) || field.tagName!=='SELECT' && !['checkbox','radio'].includes(field.type))) continue;
      if (field.tagName==='SELECT') {
        for (const option of field.options || field.selectedOptions) privateLabels.push(clean(option.label));
      } else if (['checkbox','radio'].includes(field.type)) privateLabels.push(fieldLabel);
      else if (field.value) privateLabels.push(clean(field.value));
    }
    for (const [,s] of state.staged) {
      if (!s.material || s.display.length>100 || secret.test(s.display) || identifier.test(s.display) ||
          personal.test(s.display) || /[@<>/\\]|\bwww\.|\w\.\w|\d{6,}/i.test(s.display)) continue;
      const lower=clean(s.display).toLocaleLowerCase();
      if (privateLabels.some(privateLabel=>privateLabel && lower.includes(privateLabel.toLocaleLowerCase()))) continue;
      return s.display;
    }
    return '';
  }
  async function assignmentProof(){
    if(!el.form)return null;
    const titles=[],recipients=[];
    for(const field of el.form.elements){
      if(!visible(field) || field.disabled || field.matches(':disabled'))continue;
      const staged=state.staged.get(field),name=clean(label(field)).replace(/[:*]\s*$/,'');
      const group=field.closest('fieldset')?.querySelector('legend')?.innerText || '';
      if(materialColumn.test(name) || /^(?:name|title) of (?:the )?(?:activity|assignment|lesson|resource)$/i.test(name)){
        if(field.tagName==='SELECT')titles.push(canon(staged?.option?.label || field.selectedOptions?.[0]?.label));
        else if(['text','textarea','search'].includes(field.type))titles.push(canon(staged?.value ?? field.value));
      }
      if(!recipientColumn.test(name) && !recipientColumn.test(clean(group)))continue;
      if(field.tagName==='SELECT'){
        const chosen=staged?.option ? [staged.option] : [...field.selectedOptions];
        for(const option of chosen) {
          const recipient=canon(option.label);
          if(!recipient || !option.value || [...(field.options || chosen)].filter(o=>canon(o.label)===recipient).length!==1)return null;
          recipients.push(recipient);
        }
      } else if(['checkbox','radio'].includes(field.type) && (staged ? staged.value===true:field.checked))recipients.push(canon(name));
    }
    if(titles.length!==1 || !titles[0] || !recipients.length || recipients.length>128 ||
       recipients.some(r=>!r) || recipients.length!==new Set(recipients).size)return null;
    const material=await hash(['material',titles[0]]);
    const targets=(await Promise.all(recipients.map(r=>hash(['recipient',material,r])))).sort();
    return {version:1,material,targets,before:await seenTargets(material)};
  }
  const materialLabel=/^(?:(?:activity|skill|lesson|practice|resource)(?: (?:name|title))?|(?:name|title) of (?:the )?(?:activity|skill|lesson|practice|resource))$/i;
  if (mode === 'choose' || mode === 'act') {
    if (action.kind==='open' && kind==='link') {
      if (ordinaryLink(el,entry.localLabel)) return {navigate:entry.href};
    }
    if (action.kind==='fill' && ['search','text'].includes(kind)) {
      if (typeof action.value !== 'string' || !action.value.trim() || action.value.length>300 || identifier.test(action.value)) return fail('Choose short instructional text without private details.');
      const search = kind==='search' && getSearch(el,action.value);
      if (search) return {navigate:search};
      if (data.readOnly) return fail('This site restricts automated submissions. Use its reading controls.');
      if (!el.form) return fail('This field may save immediately. Complete it on the teaching site.');
      state.staged.set(el,{label:entry.localLabel,value:action.value,display:action.value,form:el.form,
        material:kind==='text' && materialLabel.test(entry.localLabel)});
      return {staged:true};
    }
    if (action.kind==='select' && ['select','choice'].includes(kind)) {
      if (!el.form) return fail('This control may save immediately. Complete it on the teaching site.');
      if (data.readOnly && entry.priv) return fail('This selection belongs to a restricted submission.');
      if (entry.priv && mode!=='choose') return {choose:true,label:entry.localLabel,
        namedRecipient:kind==='select' && entry.recipient && entry.completeOptions,
        classChoice:kind==='select' && entry.classChoice===true && entry.completeOptions,
        options:kind==='choice' ? [entry.localLabel] : entry.options.map(o=>clean(o.label))};
      const index = entry.priv ? data.index : /^o[1-9]\d*$/.test(action.option || '') ? Number(action.option.slice(1))-1 : -1;
      const option = entry.options[index];
      if (kind==='select' && (!option || option.parentElement?.closest('select')!==el || option.disabled)) return fail('Choose a current option.');
      if (kind==='select' && data.expectedLabel && clean(option.label)!==data.expectedLabel) return fail('The recipient changed. Choose again.');
      const search = !entry.priv && kind==='select' && getSearch(el,option.value);
      if (search) return {navigate:search};
      if (data.readOnly) return fail('This site restricts automated submissions. Use its reading controls.');
      state.staged.set(el,{label:entry.localLabel,option,value:kind==='choice' ? true : option.value,
        display:kind==='choice' ? 'Selected' : clean(option.label),form:el.form,
        material:kind==='select' && !entry.priv && materialLabel.test(entry.localLabel)});
      return {staged:true};
    }
    if (!((action.kind==='open' && kind==='link') || (action.kind==='click' && kind==='button'))) return fail('This action does not match the visible control.');
    const sameForm = [...state.staged.entries()].every(([field,s]) => field.form === el.form && s.form===el.form);
    if (!sameForm) return fail('The staged fields belong to another form. Review the page again.');
    if (action.kind==='click' && pagination(el,entry.localLabel) && !state.staged.size) return {pageTurn:true};
    if (togglesView(el,entry.localLabel) && !state.staged.size) { el.click(); return {changed:true}; }
    if (data.readOnly) return fail('This site restricts automated submissions. Use its reading controls.');
    if ((el.target && el.target!=='_self') || (el.formTarget && el.formTarget!=='_self') ||
        (el.form?.target && el.form.target!=='_self')) return fail('This control sends work to another tab.');
    const {fields,fingerprint}=reviewedForm(true);
    let expected = ['assign','suggest','save','publish','create','update','submit','add','bookmark','send','complete','share']
      .filter(verb => entry.localLabel.toLowerCase().includes(verb))
      .map(verb=>({assign:'assigned',suggest:'suggested',save:'saved',publish:'published',create:'created',update:'updated',submit:'submitted',add:'added',bookmark:'bookmarked',send:'sent',complete:'completed',share:'shared'})[verb]);
    const formRoute=el.form ? new URL(el.form.action,location.href).pathname : '';
    const assignmentTarget=/\bassign(?:ment)?s?\b/i.test(formRoute.replace(/[^a-z0-9]/gi,' '));
    const assignment=(expected.includes('assigned') || assignmentTarget || expected.some(word=>['saved','published','submitted'].includes(word))) ?
      await assignmentProof() : null;
    const isAssignment=!!assignment || assignmentTarget || expected.includes('assigned');
    if(isAssignment)expected=['assigned'];
    if(assignment?.before?.some(target=>assignment.targets.includes(target)))return fail('The assignment list already includes this material for a selected recipient. Review it in the teaching site.');
    state.pending = {el,form:el.form,ref:action.ref,fingerprint,baseline:isAssignment ? []:notices(),expected,destination:destination(),assignment};
    return {preview:true,label:entry.localLabel,fields,material:instructionalMaterial(),baseline:state.pending.baseline,expected,
      ...(assignment && {assignment}),fromURL:location.href.split('#')[0]};
  }
  if (mode === 'commit') {
    if (dispatched || document.hidden) return fail('This change was already attempted or the document is hidden.');
    const pending=state.pending;
    delete state.pending;
    const sameDestination=()=>pending && pending.el===el && pending.ref===action.ref && el.form===pending.form &&
      destination()===pending.destination && safeForm(el) && inspect(el)?.localLabel===entry.localLabel;
    if (pending?.assignment?.before && JSON.stringify(await seenTargets(pending.assignment.material))!==JSON.stringify(pending.assignment.before)) return fail('The assignment list changed. Review it before continuing.');
    if (!sameDestination() || reviewedForm(true).fingerprint!==pending.fingerprint) return fail('This form changed. Review it again.');
    const staged=[...state.staged.entries()];
    const changed=()=>staged.some(([field,s])=>!visible(field)||field.disabled||field.matches(':disabled')||field.form!==el.form||label(field)!==s.label||
      (s.option && (s.option.parentElement?.closest('select')!==field || s.option.disabled || s.option.value!==s.value || clean(s.option.label)!==s.display)));
    if (changed()) return fail('A selected field changed.');
    for (const [field,s] of staged) {
      if(!sameDestination() || changed() || reviewedForm(true).fingerprint!==pending.fingerprint)return fail('The reviewed form changed during entry.');
      if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return fail('Page changed during approval.');
      state.dispatched=dispatched=true;
      const property=['checkbox','radio'].includes(field.type) ? 'checked' : 'value';
      const setter=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field),property)?.set;
      if (setter) setter.call(field,s.value); else field[property]=s.value;
      field.dispatchEvent(new Event('input',{bubbles:true}));
      field.dispatchEvent(new Event('change',{bubbles:true}));
    }
    if (staged.length) await new Promise(resolve=>setTimeout(resolve,100));
    if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return fail('Page changed before submission.');
    if (document.hidden || globalThis.__luliaSiteWork!==state || changed() || (el.form && !el.form.reportValidity()) ||
        !sameDestination() || reviewedForm(false).fingerprint!==pending.fingerprint) return fail('The reviewed form changed before submission.');
    state.staged.clear();
    const baseline=pending.expected.includes('assigned') ? []:notices();
    state.submissionBaseline=baseline;
    state.dispatched=dispatched=true;
    el.click();
    return {sent:true,baseline};
  }
  return fail('This page action is unavailable.');
}

export function siteIndicator(origin,sessionId,show,fingerprint) {
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  if (location.origin!==origin || window!==window.top) return {ok:false};
  const prior=globalThis.__luliaSiteIndicator;
  if (!show) {
    if (prior?.sessionId===sessionId) { clearInterval(prior.timer); prior.host.remove(); delete globalThis.__luliaSiteIndicator; }
    if (globalThis.__luliaSiteWork?.id===sessionId) delete globalThis.__luliaSiteWork;
    if (globalThis.__luliaGeneralAgent?.sessionId===sessionId) delete globalThis.__luliaGeneralAgent;
    return {ok:true};
  }
  if (prior?.sessionId===sessionId && prior.host.isConnected) return {ok:true};
  if (prior) { clearInterval(prior.timer); prior.host.remove(); }
  const host=document.createElement('div');
  host.id='lulia-site-work-indicator';
  host.style.cssText='all:initial!important;position:fixed!important;bottom:14px!important;right:14px!important;z-index:2147483647!important;display:block!important;';
  const root=host.attachShadow({mode:'open'});
  const banner=document.createElement('div');
  banner.style.cssText='display:flex;align-items:center;gap:14px;background:#fffcf5;color:#362d28;border:1px solid #b7a996;border-radius:9px;padding:8px 12px;box-shadow:0 2px 10px #0002;font:600 14px system-ui;';
  const button=document.createElement('button');
  button.type='button'; button.textContent='Stop'; button.style.cssText='background:white;color:#362d28;border:1px solid #b7a996;border-radius:6px;padding:5px 10px;cursor:pointer;';
  button.addEventListener('click',e=>{ if (e.isTrusted) void chrome.runtime.sendMessage({type:'sitePageStop',sessionId}); });
  banner.append(document.createTextNode('Lulia is working here'),button); root.append(banner);
  document.documentElement.append(host);
  const timer=setInterval(async()=>{
    try { if (await chrome.runtime.sendMessage({type:'siteIndicatorActive',sessionId})) return; } catch {}
    if (globalThis.__luliaSiteIndicator?.sessionId===sessionId) {
      clearInterval(timer); host.remove(); delete globalThis.__luliaSiteIndicator;
      if (globalThis.__luliaSiteWork?.id===sessionId) delete globalThis.__luliaSiteWork;
      if (globalThis.__luliaGeneralAgent?.sessionId===sessionId) delete globalThis.__luliaGeneralAgent;
    }
  },12000);
  globalThis.__luliaSiteIndicator={sessionId,host,timer};
  return {ok:true};
}
