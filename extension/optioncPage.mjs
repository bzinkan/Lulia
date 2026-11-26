// Chrome serializes this function into its isolated world. Read only the controls
// needed for assignment entry. Names and cell values stay out of model requests.
export function optioncPage(origin, op, request = {}) {
  const fail = error => ({error});
  if (origin !== 'https://nextgensms.optionc.com' || location.origin !== origin ||
      window !== window.top || document.visibilityState !== 'visible') return fail('Return to the attached OptionC tab.');
  const clean = value => String(value ?? '').replace(/\s+/g, ' ').trim();
  const key = value => clean(value).toLowerCase();
  const restricted = /(?:login|logout|password|impersonat|term[-_\s]*grades?|report[-_\s]*cards?|final[-_\s]*grades?|publish|admin|delete|remove)/i;
  const local = value => {
    try {
      const url = new URL(value, location.href);
      return url.origin === origin && !url.username && !url.password && !restricted.test(decodeURIComponent(url.pathname + url.search + url.hash));
    } catch { return false; }
  };
  if (!local(location.href) || document.querySelector('input[type=password]')) return fail('Open the teacher assignment gradebook in OptionC.');
  const visible = el => !!(el && el.isConnected && !el.closest('[hidden],[inert],[aria-hidden=true]') &&
    el.getClientRects().length && (!el.checkVisibility || el.checkVisibility({visibilityProperty:true,opacityProperty:true})));
  const find = (selector, root = document) => [...root.querySelectorAll(selector)].filter(visible);
  const enabled = el => !el.matches(':disabled,[readonly],[aria-disabled=true]');
  const label = el => {
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
    const names = (el.getAttribute('aria-labelledby') || '').split(/\s+/).map(id => document.getElementById(id)?.innerText || '').join(' ').trim();
    if (names) return clean(names);
    if (el.labels?.length) {
      return clean([...el.labels].map(l => { const copy = l.cloneNode(true);
        copy.querySelectorAll('input,select,textarea,button').forEach(item => item.remove()); return copy.textContent;
      }).join(' ')).replace(/[:*]\s*$/,'').trim();
    }
    return clean(el.innerText || el.getAttribute('title') || el.getAttribute('placeholder') ||
      (el.type==='submit' || el.type==='button' ? el.value : '') || el.name);
  };
  const selected = sel => clean(sel?.selectedOptions?.[0]?.textContent);
  const options = sel => sel ? [...sel.options].filter(o=>o.value && !o.disabled).map(o=>clean(o.textContent)) : [];
  const one = matches => matches.length === 1 ? matches[0] : null;
  const selects = find('select').filter(enabled);
  function picker(pattern) {return one(selects.filter(el=>pattern.test(label(el))));}
  const sections = picker(/^(?:class(?:es)?|course(?: section)?|section)$/i);
  const terms = picker(/^(?:grading (?:period|term)|marking period|term|quarter|trimester|semester)$/i);
  const assignments = picker(/^(?:select )?assignments?$/i);
  // The currently selected class/term is required even if controls use static captions.
  function caption(kind, pattern) {
    const node = one(find('[aria-label]').filter(el => !el.matches('select,input,button,a') && pattern.test(el.getAttribute('aria-label'))));
    if (node) return clean(node.innerText);
    const heading = one(find('h1,h2,h3').map(el=>clean(el.innerText)).filter(t=>key(t).startsWith(kind + ': ')));
    return heading ? clean(heading.split(':').slice(1).join(':')) : '';
  }
  const currentContext = () => ({
    section: (sections?.value && selected(sections)) || caption('class', /^(?:current (?:class|section)|class section)$/i),
    term: (terms?.value && selected(terms)) || caption('term', /^current (?:grading |marking )?(?:term|period)$/i),
  });
  const context = currentContext(), hrefAtRead=location.href;
  function stillInSection() {
    const present=currentContext();
    return document.visibilityState==='visible' && location.href===hrefAtRead && (!sections || sections.isConnected) &&
      (!terms || terms.isConnected) && same(present.section,request.section) && same(present.term,request.term);
  }
  const same = (a,b) => !!a && key(a) === key(b);
  const scopeOK = same(context.section, request.section) && same(context.term, request.term);
  const links = find('a[href],button[type=button],[role=tab]').filter(el =>
    enabled(el) && !el.closest('form,table,[role=grid]') && !restricted.test(label(el)) &&
    (!el.hasAttribute('href') || local(el.href)) && !el.target);
  const nav = new Map();
  function link(kind, pattern) {
    const match = one(links.filter(el => pattern.test(label(el))));
    if (match) nav.set(kind, () => match.click());
  }
  function option(kind, sel, value) {
    if (!sel || !value || same(selected(sel),value)) return;
    const choice = one([...sel.options].filter(o=>!o.disabled && o.value && same(o.textContent,value)));
    if (choice) nav.set(kind, () => {sel.value=choice.value; sel.dispatchEvent(new Event('change',{bubbles:true}));});
  }
  link('classes', /^my classes$/i);
  if (request.section && !same(context.section, request.section)) {
    option('section',sections, request.section);
    if (!nav.has('section')) {
      const chosen = one(links.filter(el=>same(label(el),request.section)));
      if (chosen) nav.set('section',()=>chosen.click());
    }
  }
  link('gradebook', /^(?:grade\s?book|assignments and grades)$/i);
  if (same(context.section,request.section)) option('term', terms,request.term);
  if (scopeOK) {
    option('assignment', assignments,request.title);
    const assignmentLink = one(links.filter(el=>same(label(el),request.title)));
    if (!nav.has('assignment') && assignmentLink) nav.set('assignment',()=>assignmentLink.click());
  }
  const sectionOptions=options(sections), termOptions=options(terms);
  const numeric = value => /^\d+(?:\.\d+)?$/.test(clean(value)) ? Number(value) : null;
  const tableCandidates = [];
  for (const table of scopeOK ? find('table') : []) {
    const header = [...table.rows].find(row => visible(row) && [...row.cells].some(c=>c.tagName==='TH'));
    if (!header) continue;
    const heads=[...header.cells].map(c=>clean(c.innerText));
    if ([...header.cells].some(cell=>cell.colSpan!==1 || cell.rowSpan!==1) ||
      [...table.rows].some(tr=>tr!==header && [...tr.cells].some(c=>c.tagName==='TH' && c.scope!=='row'))) continue;
    function uniqueIndex(predicate) {
      const indexes=heads.flatMap((h,i)=>predicate(h) ? [i] : []);
      return indexes.length===1 ? indexes[0] : -1;
    }
    const student=uniqueIndex(h=>/^(?:student(?: name)?|name|learner)$/i.test(h));
    if (student < 0) continue;
    const chosen = assignments ? same(selected(assignments),request.title) :
      find('h1,h2,h3,caption,[aria-label="Current assignment"]').some(el=>same(el.innerText,request.title));
    const namedCount=heads.filter(h=>same(h,request.title)).length;
    if (namedCount>1 || assignments && listedTwice(assignments,request.title)) continue;
    let score=uniqueIndex(h=>same(h,request.title));
    if (score < 0 && chosen) score=uniqueIndex(h=>/^(?:grade|points earned|score)(?:\s*\(.*\))?$/i.test(h));
    const maxima=[header.cells[score]?.getAttribute('data-points-possible'),
      heads[score]?.match(/\((?:out of\s*)?(\d+(?:\.\d+)?)\s*(?:points?)?\)$/i)?.[1],
      ...(chosen ? find('[aria-label="points possible" i],[aria-label="total points" i]').map(el=>el.value || el.innerText) : []),
      ...(chosen ? find('dt,label,span').map(el=>clean(el.innerText).match(/^(?:total points|points possible)\s*:\s*(\d+(?:\.\d+)?)$/i)?.[1]) : [])
    ].filter(Boolean).map(numeric);
    const max=new Set(maxima).size===1 ? maxima[0] : null;
    const roster=[];
    for (const tr of [...table.rows].filter(tr=>tr!==header && visible(tr))) {
      const name=clean(tr.cells[student]?.innerText);
      if (!name || tr.cells.length!==heads.length || [...tr.cells].some(c=>c.colSpan!==1 || c.rowSpan!==1) || tr.parentElement.tagName==='TFOOT') continue;
      const cell=tr.cells[score];
      const input=cell && one(find('input[type=number],input[type=text],input:not([type])',cell));
      const status=heads.findIndex(h=>/^(?:status|grade status)$/i.test(h));
      const flag=status>=0 ? tr.cells[status]?.querySelector('select') : null;
      const mark=status>=0 ? clean(flag ? selected(flag) : tr.cells[status]?.innerText) : '';
      const special=mark && !/^(?:graded|normal)$/i.test(mark);
      roster.push({name,before:input?.value ?? clean(cell?.innerText),editable:!!input && enabled(input) && !special,input});
    }
    if (roster.length) tableCandidates.push({roster,score,points:numeric(max)});
  }
  function listedTwice(sel,value) {return options(sel).filter(item=>same(item,value)).length>1;}
  const grid=one(tableCandidates.filter(t=>t.score>=0 && t.points>0));
  const roster=grid || one(tableCandidates);
  const inventory=options(assignments), listed=inventory.some(title=>same(title,request.title));
  const missing=scopeOK && !!assignments && !listed && !grid && !!roster;
  if (missing) link('addAssignment', /^(?:add|new|create) assignment$/i);
  const creating = find('form').map(form=>{
    if (!local(form.action) || !/post/i.test(form.method)) return null;
    const controls=find('input,select,textarea',form).filter(enabled);
    const field = pattern => one(controls.filter(input=>pattern.test(label(input))));
    const title=field(/^assignment (?:name|title)$/i), points=field(/^(?:total points|points possible|maximum points)$/i);
    const category=field(/^(?:assignment )?category$/i);
    const submit=one(find('button,input[type=submit]',form).filter(el=>enabled(el) && /^(?:save|create|add)(?: assignment)?$/i.test(label(el)) &&
      (!el.hasAttribute('formaction') || local(el.formAction))));
    if (!title || !points || category?.tagName!=='SELECT' || !submit || form.target || submit.formTarget) return null;
    const extra=controls.filter(el=>![title,points,category,submit].includes(el) &&
      (/date/i.test(label(el)) || el.required || /grade type/i.test(label(el))));
    const extras=extra.map(el=>({name:label(el),type:el.tagName==='SELECT'?'select':el.type,
      value:el.tagName==='SELECT' ? selected(el) : el.value,options:options(el.tagName==='SELECT' ? el : null),required:el.required}));
    if (extras.some(f=>!f.name || !['date','select'].includes(f.type)) || new Set(extras.map(f=>f.name)).size!==extras.length) return null;
    return {title,points,category,submit,extra,extras,form};
  }).filter(Boolean);
  const form=one(creating);
  // Ordinary navigation can be discovered after the build. Keep captions and route
  // segments within a public UI vocabulary so neither personal links nor actions
  // are candidates. All hrefs and their resolution stay in the attached document.
  function navigationLinks() {
    const words=new Set(('academic academics assessment assessments assignment assignments book books center class classes classroom course courses '+
      'dashboard directory faculty grade gradebook grades grading home instruction instructional learning list management menu my of overview '+
      'portal resources school section sections staff teaching teacher teachers the tools view workspace workspaces and for').split(' '));
    const routeWords=new Set([...words,...'app area default index main module modules nav navigation page pages sms'.split(' ')]);
    function routePart(value) {
      const pieces=value.replace(/([a-z])([A-Z])/g,'$1 $2').toLowerCase().split(/[-_ ]/);
      return pieces.length>0 && pieces.every(piece=>routeWords.has(piece));
    }
    function destination(el) {
      if (!local(el.href)) return null;
      const url=new URL(el.href,location.href);
      if (url.protocol!=='https:' || url.href===location.href || url.hash || url.href.length>1024) return null;
      const segments=url.pathname.replace(/\.(?:aspx?|html?)$/i,'').split('/').filter(Boolean);
      if (segments.length>8 || !segments.every(routePart)) return null;
      for (const [name,value] of url.searchParams)
        if (!['area','module','page','section','tab','view'].includes(name) || !routePart(value)) return null;
      return url.href;
    }
    function publicCaption(text) {
      const normalized=key(text).replace(/\s*&\s*/g,' and ');
      const tokens=normalized.split(' ');
      if (normalized.length>56 || tokens.length>5 || !tokens.every(word=>words.has(word)) ||
          tokens.every(word=>['my','the','of','and','for','view'].includes(word))) return null;
      return tokens.join(' ');
    }
    // FNV-1a identifies an observed link. The worker also binds the choice to
    // its document and the page repeats the URL checks just before navigation.
    function identifier(href,title) {
      let hash=0xcbf29ce484222325n;
      for (const char of href+'\n'+title)
        hash=BigInt.asUintN(64,(hash ^ BigInt(char.charCodeAt(0)))*0x100000001b3n);
      return 'link_'+hash.toString(16).padStart(16,'0');
    }
    const candidates=[];
    for (const el of find('nav a[href],[role="navigation"] a[href]')) {
      if (!enabled(el) || el.closest('form,table,[role=grid],[role=table],[contenteditable=true],[onclick],[data-method],[data-turbo-method],[hx-post],[hx-put],[hx-patch],[hx-delete]') ||
          el.matches('[download],[ping],[form],[role]:not([role=link]):not([role=menuitem])') || (el.target && el.target!=='_self') ||
          el.getAttributeNames().some(name=>name.startsWith('on'))) continue;
      const title=publicCaption(el.innerText);
      if (!title || publicCaption(label(el))!==title) continue;
      const href=destination(el);
      if (href) candidates.push({kind:identifier(href,title),label:title,href});
    }
    const counts=new Map();
    for (const item of candidates)
      for (const value of [item.kind,item.label,item.href]) counts.set(value,(counts.get(value) || 0)+1);
    return candidates.filter(item=>[item.kind,item.label,item.href].every(value=>counts.get(value)===1) &&
      !(nav.has('classes') && item.label==='my classes') &&
      !(nav.has('gradebook') && ['gradebook','grade book','assignments and grades'].includes(item.label))).slice(0,8);
  }
  const publicRows=(roster?.roster || []).map(({input,...row})=>row);
  if (op==='observe') return {context,sectionOptions,termOptions,controls:[...nav.keys()],
    navigationLinks:navigationLinks().map(({kind,label})=>({kind,label})),
    grid:!!grid,missing,points:grid?.points,rows:publicRows,form:form && {
      categories:options(form.category),category:form.category.value ? selected(form.category):'',extra:form.extras}};
  if (op==='navigate') {
    if (/^link_[a-f0-9]{16}$/.test(request.kind)) {
      const choice=navigationLinks().find(item=>item.kind===request.kind);
      if (!choice) return fail('The OptionC navigation link changed. Check the current page.');
      // Follow only this verified GET address. Page-defined click handlers
      // cannot turn a read-only navigation into a form submission.
      location.assign(choice.href); return {ok:true};
    }
    if (!nav.has(request.kind)) return fail('The OptionC control changed. Check the current page.');
    nav.get(request.kind)(); return {ok:true};
  }
  if (!scopeOK) return fail('The OptionC class or grading period changed. Review the destination again.');
  function enter(input,value) {
    const setter=Object.getOwnPropertyDescriptor(input.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype,'value')?.set;
    if (!setter) throw new Error('Unsupported OptionC grade control.');
    setter.call(input,String(value));
    input.dispatchEvent(new Event('input',{bubbles:true}));
    input.dispatchEvent(new Event('change',{bubbles:true}));
  }
  if (op==='create' && form && request.points>0 && !listed && !grid) {
    const cat=one([...form.category.options].filter(o=>same(o.textContent,request.category) && o.value && !o.disabled));
    if (!cat || form.title.value && !same(form.title.value,request.title)) return fail('The new assignment form changed. Review it again.');
    const values=[];
    for (const [i,extra] of form.extras.entries()) {
      const value=request.extra?.[extra.name];
      if (extra.required && !value) return fail('Complete the required assignment settings.');
      if (!value) continue;
      const field=form.extra[i];
      if (extra.type==='select') {
        const selected=one([...field.options].filter(o=>same(o.textContent,value) && !o.disabled));
        if (!selected) return fail('The assignment settings changed.');
        values.push([field,selected.value]);
      } else if (/^\d{4}-\d{2}-\d{2}$/.test(value)) values.push([field,value]);
      else return fail('Choose a valid assignment date.');
    }
    enter(form.title,request.title); enter(form.points,request.points); enter(form.category,cat.value);
    for (const [field,value] of values) enter(field,value);
    if (!stillInSection() || !visible(form.submit) || !enabled(form.submit) || form.submit.form!==form.form ||
        !local(form.submit.getAttribute('formaction') || form.form.action) || form.form.target || form.submit.formTarget ||
        (form.submit.getAttribute('formmethod') || form.form.method).toLowerCase()!=='post' ||
        !form.form.checkValidity()) return fail('The assignment form changed or needs additional details.');
    form.submit.click(); return {ok:true};
  }
  if (op==='write' && grid && grid.points===request.points) {
    const target=one(grid.roster.filter(row=>same(row.name,request.name)));
    if (!target?.editable || String(target.before).trim()!==request.before ||
      !Number.isFinite(request.earned) || request.earned<0 || request.earned>request.points)
      return fail('This grade changed. Review the current OptionC value.');
    const form=target.input.form;
    if (form && (!local(form.action) || form.target || form.method.toLowerCase()!=='post')) return fail('This form has an unsupported destination.');
    const otherEdits = [...(form || document).querySelectorAll('input:not([type=hidden]),textarea,select')].some(el=>
      visible(el) && el!==target.input && (el.tagName==='SELECT' ? [...el.options].some(opt=>opt.defaultSelected) &&
        [...el.options].some(opt=>opt.selected!==opt.defaultSelected) :
        /^(?:checkbox|radio)$/.test(el.type) ? el.checked!==el.defaultChecked : el.value!==el.defaultValue));
    if(otherEdits) return fail('Save or discard other pending OptionC edits, then review the grades again.');
    const save=find('button,input[type=submit]',form || document).filter(el=>enabled(el) &&
      (form ? /^(?:save(?: grades?| scores?| changes)?)$/i : /^save (?:grades?|scores?)$/i).test(label(el)));
    if (save.length>1 || save.some(el=>el.formTarget || el.hasAttribute('formaction') && !local(el.formAction)))
      return fail('OptionC has ambiguous save controls.');
    enter(target.input,request.earned); target.input.blur();
    if (save.length) {
      const submit=save[0];
      if (!stillInSection() || !visible(submit) || !enabled(submit) || form && submit.form!==form ||
        submit.formTarget || submit.form && (!local(submit.getAttribute('formaction') || submit.form.action) || submit.form.target ||
          (submit.getAttribute('formmethod') || submit.form.method).toLowerCase()!=='post'))
        return fail('Check whether OptionC saved this change before resuming.');
      submit.click();
    }
    return {ok:true};
  }
  return fail('The required OptionC assignment controls are unavailable. Check the gradebook and review again.');
}
