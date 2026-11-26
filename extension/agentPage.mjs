// chrome.scripting serializes this function into the attached main document.
// Keep every DOM node, local caption, URL and form value in the isolated world.
export async function agentPage(origin, mode, data = {}, fingerprint) {
  const safe=globalThis.__luliaSchoolSafety;
  if (fingerprint && !safe?.isCurrent(fingerprint)) return {safetyChanged:true};
  const fail=()=>({error:'The available teaching controls changed. Inspect the attached page again.'});
  const clean=value=>String(value ?? '').replace(/\s+/g,' ').trim();
  const lower=value=>clean(value).toLowerCase();
  const dedicated=/(?:^|\.)(?:ixl\.(?:com|ca|co\.uk|com\.au|co\.nz|ie)|quill\.org|classdojo\.com|optionc\.com|youtube\.com|youtube-nocookie\.com|youtu\.be|lulialessonlab\.com)$/;
  if (!data.sessionId || !data.revision || !['observe','act'].includes(mode) || window!==window.top ||
      location.origin!==origin || dedicated.test(location.hostname.toLowerCase().replace(/\.$/,'')) ||
      (location.protocol!=='https:' && !(location.protocol==='http:' && ['localhost','127.0.0.1'].includes(location.hostname))) ||
      document.visibilityState!=='visible') return fail();
  const privateArea='table,[role=table],[role=grid],[role=row],[data-private],[data-student-id],[data-user-id],[contenteditable=true]';
  const hiddenArea='[hidden],[inert],[aria-hidden=true]';
  const actions='[onclick],[onpointerdown],[onmousedown],[formaction],[data-method],[data-action],[data-confirm],[data-turbo-method],[hx-post],[hx-put],[hx-delete],[hx-patch]';
  const restricted=/\b(?:account|admin|auth|billing|messages?|chat|captcha|contacts?|credentials?|emails?|family|financial|grades?|gradebook|health record|impersonate|invoice|login|logout|medical|members?|parents?|password|participants?|passcode|payment|people|person|profiles?|recipients?|records?|rosters?|settings|signin|signout|scores?|students?|submissions?|users?)\b/i;
  const mutation=/\b(?:accept|add|apply|approve|archive|assign|award|basket|cancel|cart|checkout|claim|commit|complete|confirm|create|deactivate|delete|disable|download|edit|email|enable|enroll?|erase|execute|export|favorite|grant|import|invite|join|like|lock|mark|modify|order|pay|post|publish|purchase|register|remove|rename|reorder|reset|revoke|save|send|set|share|sign|submit|subscribe|transfer|unenroll?|unlock|unsubscribe|update|upload|vote|withdraw|write)\b/i;
  const secret=/@|:\/\/|\b\d{3}[-. ]\d{2}[-. ]\d{4}\b|\b(?:password|api key|session token|social security|verification code|date of birth)\b/i;
  function words(value) {return lower(String(value).replace(/([a-z])([A-Z])/g,'$1 $2')).replace(/[^a-z0-9]+/g,' ').trim();}
  function urlFor(value, reviewedFormPage=false) {
    let url;
    try {url=new URL(value,location.href);} catch {return null;}
    if (url.origin!==origin || url.username || url.password || url.href.length>1800 || url.protocol!==location.protocol ||
        /(?:[%](?:25|2f|5c)|\\)/i.test(url.pathname) || /\.(?:zip|pdf|docx?|xlsx?|pptx?|js|exe|mp[34]|png|jpe?g|csv)$/i.test(url.pathname)) return null;
    let route;
    try {route=words(decodeURIComponent(url.pathname+url.hash));} catch {return null;}
    // Native editors have their own preview/commit adapter. Only the current
    // document may use this exception; a proposed navigation always uses the default.
    const editableRoute=reviewedFormPage ? route.replace(/\b(?:assign|create|edit|save)\b/gi,'') : route;
    if (restricted.test(route) || mutation.test(editableRoute) || (fingerprint && !safe?.permitsURL(url.href))) return null;
    for(const [name,val] of url.searchParams) {
      if (!/^(?:q|query|search|keyword|topic|subject|format|type|level|category|filter|grade|sort|orderBy|page|p|id|unit|lesson|course|resource|view|tab|lang|language|v)$/i.test(name) ||
          val.length>150 || /[:/\\@%]/.test(val) || secret.test(val) || restricted.test(words(val)) || mutation.test(words(val))) return null;
    }
    return url;
  }
  const nativeEditor=!urlFor(location.href);
  if (nativeEditor && (mode!=='observe' || !urlFor(location.href,true))) return fail();
  if ([...document.querySelectorAll('input[type=password],iframe[src*="recaptcha"],iframe[src*="hcaptcha"],[data-sitekey]')]
       .some(el=>el.getClientRects().length && !el.closest(hiddenArea))) return fail();
  if (nativeEditor) {
    const hasEditor=Array.from(document.forms).some(form=>form.getClientRects().length && !form.closest(hiddenArea) &&
      form.querySelector('select,input[type=text],textarea') && form.querySelector('button,input[type=submit]'));
    return hasEditor ? {controls:[],hasSearchTopic:false,needsTakeover:false} : fail();
  }
  const viewport={w:document.documentElement.clientWidth || innerWidth,h:document.documentElement.clientHeight || innerHeight};
  function geometry(el) {
    if (!el.isConnected || el.closest(hiddenArea) || !el.getClientRects().length ||
        (el.checkVisibility && !el.checkVisibility({visibilityProperty:true,opacityProperty:true}))) return null;
    const r=el.getBoundingClientRect(),left=Math.max(0,r.left),right=Math.min(viewport.w,r.right),
      top=Math.max(0,r.top),bottom=Math.min(viewport.h,r.bottom);
    if (right-left<2 || bottom-top<2) return null;
    const visible=[0.5,0.18,0.82].some(frac=>{
      const hit=document.elementFromPoint(left+(right-left)*frac,top+(bottom-top)*0.5);
      return hit && (hit===el || el.contains(hit));
    });
    if (!visible) return null;
    const q=(value,size)=>Math.min(10,Math.max(0,Math.round(10*value/size)));
    return {x:q(left,viewport.w),y:q(top,viewport.h),w:Math.max(1,q(right-left,viewport.w)),h:Math.max(1,q(bottom-top,viewport.h))};
  }
  function blockedContext(el) {
    if(el.closest(privateArea+',#lulia-site-work-indicator,[data-lulia-indicator]'))return true;
    for(let node=el;node;node=node.parentElement){
      if(restricted.test(words(node.getAttribute('aria-label')).replace(/\bgrade level\b/g,'')))return true;
    }
    return false;
  }
  function nameOf(el) {
    const names=clean(el.getAttribute('aria-labelledby')).split(' ').filter(Boolean).map(id=>document.getElementById(id)?.innerText || '').join(' ');
    if (el.getAttribute('aria-label') || names) return clean(el.getAttribute('aria-label') || names);
    if (el.labels?.length) return clean([...el.labels].map(l=>{const copy=l.cloneNode(true);
      copy.querySelectorAll('input,select,button,textarea').forEach(child=>child.remove());return copy.textContent;}).join(' '));
    const symbol=el.querySelector('svg use')?.getAttribute('href') || '';
    return clean(el.innerText || el.getAttribute('title') || el.querySelector('svg title')?.textContent ||
      (/^#(?:icon-|mdi-|fa-)?[a-z-]+$/i.test(symbol) ? symbol.replace(/^#(?:icon-|mdi-|fa-)?/i,'').replace(/-/g,' ') : '') ||
      el.getAttribute('placeholder'));
  }
  const known=[
    [/^(?:home|dashboard|start page)$/,'Home'],[/^(?:explore|discover|browse|materials?|resources?|resource (?:catalog|center)|catalog)$/,'Resource catalog'],
    [/^(?:my )?(?:resource )?library$/,'Library'],[/^(?:lesson plans?|lessons?)$/,'Lessons'],[/^(?:activities|activity|practice|exercises?)$/,'Activities'],
    [/^(?:videos?|media)$/,'Videos'],[/^(?:worksheets?|printables?)$/,'Worksheets'],[/^(?:slides?|presentations?)$/,'Presentations'],
    [/^(?:topics?|units?)$/,'Topics'],[/^(?:subjects?)$/,'Subjects'],[/^(?:courses?)$/,'Courses'],[/^(?:filters?|filter options)$/,'Filters'],
    [/^(?:overview|details)$/,'Overview'],[/^(?:instructions?|directions)$/,'Instructions'],[/^(?:learning (?:objectives?|targets?))$/,'Learning objectives'],
    [/^(?:main menu|navigation|menu|more|more options)$/,'Menu'],[/^(?:next|next page|forward)$/,'Next page'],[/^(?:previous|previous page|back)$/,'Previous page']];
  function caption(raw) {
    const name=words(raw), simple=name.replace(/^(?:browse|open|view|show|go to|explore|discover) (?:the )?/,'');
    return known.find(([pattern])=>pattern.test(name) || pattern.test(simple))?.[1];
  }
  const ignore=new Set(('a an about activity activities all and any as ask at attached based be build by can class classroom create currently do find for from give go how i in into '+
    'is it lesson lessons link locate look make material materials me my on open or our page please presentation resource resources search show site slides some specific students '+
    'suitable teacher teaching that the their them then this to use using video videos want website with worksheet worksheets would you your').split(' '));
  const currentSession=globalThis.__luliaGeneralAgent;
  const sourceText=clean(data.topic || data.command || (mode==='act' && currentSession?.sessionId===data.sessionId ? currentSession.command : '')).slice(0,1500);
  const topicText=sourceText.split(/\s+(?:for (?:my|the|a) |and (?:then |make |create |save )|while )/i)[0];
  const terms=[...new Set(words(topicText).split(' ').filter(w=>w.length>1 && !ignore.has(w)))].slice(0,12);
  // Unknown terms may rank resources locally. An unattended third-party GET
  // search only carries public curriculum terms, never names from a command.
  const publicTopics=new Set(('water cycle cycles evaporation condensation precipitation runoff transpiration collection groundwater weather climate atmosphere ocean oceans cloud clouds rain '+
    'food web webs chain chains ecosystem ecosystems energy habitats photosynthesis plant plants animal animals organism organisms decomposition consumers producers '+
    'chemical chemistry cellular respiration reproduction astronomy solar system earth lunar moon sun stars space planet planets rock rocks erosion sediment fossils evolution '+
    'physics forces motion electricity magnetism gravity sound light waves heat mass density matter gas solid liquid biology cells energy carbon nitrogen oxygen systems '+
    'fractions fraction decimals decimal divide division multiply multiplication addition subtraction integers algebra math mathematics geometry area perimeter volume '+
    'ratios percentages percent proportional probability graphs graph data statistics equation equations quadratic exponential pythagorean theorem calculus symmetry '+
    'literacy reading writing sentence sentences grammar punctuation nouns verbs vocabulary poetry literature phonics comprehension metaphors similes narrative persuasive '+
    'history geography ancient world industrial revolution civil war civilizations government constitution economics culture maps science social studies engineering design '+
    'programming code computer algorithms coding algorithm art music rhythm pattern patterns languages spanish french numbers grade introductory intermediate advanced').split(' '));
  const query=!secret.test(sourceText) && terms.length && terms.every(t=>publicTopics.has(t)) ? terms.join(' ') : '';
  function match(text) {
    const local=new Set(words(text).split(' '));
    return Math.min(3,terms.filter(term=>local.has(term)).length);
  }
  const prior=globalThis.__luliaGeneralAgent;
  const state=prior?.sessionId===data.sessionId ? prior : {sessionId:data.sessionId,ids:new WeakMap(),entries:new Map()};
  function ref(el,variant='g') {
    let variants=state.ids.get(el);
    if(!variants) {variants=new Map();state.ids.set(el,variants);}
    if(!variants.has(variant)) variants.set(variant,(variant==='o'?'o':'g')+crypto.randomUUID().replace(/-/g,'').slice(-16));
    return variants.get(variant);
  }

  // The only possible images are these five newly drawn 24×24 stencils.
  // Never rasterize an arbitrary SVG, image, text node or page screenshot.
  const masks={
  "menu": "0000000000000000000000000000001ffff81ffff80000000000000000000000001ffff81ffff80000000000000000000000001ffff81ffff8000000000000000000000000000000",
  "search": "00000000000001f00007fc000e0e001c07001803003001803001803001803001803001801807001c07000e0f0007ff8001f1c00000e000007000003800001c00000c000004000000",
  "grid": "0000000000000000001fe7f81fe7f81fe7f81fe7f81fe7f81fe7f81fe7f81fe7f80000000000001fe7f81fe7f81fe7f81fe7f81fe7f81fe7f81fe7f81fe7f8000000000000000000",
  "forward": "00000000000000000000000001800000c000006000003000001800000c00000600000300000300000600000c0000180000300000600000c000018000000000000000000000000000",
  "back": "000000000000000000000000000180000300000600000c0000180000300000600000c00000c000006000003000001800000c00000600000300000180000000000000000000000000"
};
  function icon(el) {
    const svg=el.querySelector('svg');
    if(!svg || el.querySelectorAll('svg').length!==1 || svg.children.length>4 || svg.children.length===0 ||
       clean(svg.getAttribute('viewBox')).replace(/,/g,' ')!=='0 0 24 24' ||
       ![...svg.children].every(n=>['path','polyline','line','circle','rect'].includes(n.localName) && !n.children.length &&
         !n.getAttributeNames().some(a=>/^(?:transform|style|href|on|filter|mask|clip)/i.test(a)))) return null;
    const lines=[],circles=[],rects=[];
    function add(a,b){if(![...a,...b].every(v=>Number.isFinite(v) && v>=0 && v<=24))return false;lines.push([...a,...b]);return true;}
    for(const n of svg.children) {
      const num=k=>Number(n.getAttribute(k));
      if(n.localName==='circle') {circles.push([num('cx'),num('cy'),num('r')]);continue;}
      if(n.localName==='rect') {rects.push([num('x'),num('y'),num('width'),num('height')]);continue;}
      if(n.localName==='line') {if(!add([num('x1'),num('y1')],[num('x2'),num('y2')]))return null;continue;}
      if(n.localName==='polyline'){
        const points=clean(n.getAttribute('points'));
        if(!/^[\d., -]{1,90}$/.test(points))return null;
        const p=points.split(/[ ,]+/).map(Number);
        if(p.length!==6 || !add(p.slice(0,2),p.slice(2,4)) || !add(p.slice(2,4),p.slice(4)))return null;
        continue;
      }
      const d=clean(n.getAttribute('d'));
      if(!d || d.length>120 || !/^[MLHVmlhv\d., +\-]+$/.test(d))return null;
      const tokens=d.match(/[MLHVmlhv]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)/g) || [];
      let i=0,x=0,y=0;
      while(i<tokens.length){
        const op=tokens[i++],upper=op.toUpperCase(),relative=op!==upper, ax=relative?x:0,ay=relative?y:0;
        if(!['M','L','H','V'].includes(upper))return null;
        const nx=upper==='V'?x:ax+Number(tokens[i++]), ny=upper==='H'?y:ay+Number(tokens[i++]);
        if(!Number.isFinite(nx) || !Number.isFinite(ny) || (upper!=='M' && !add([x,y],[nx,ny])))return null;
        x=nx;y=ny;
      }
    }
    const near=(a,b,t=1.2)=>Math.abs(a-b)<=t;
    let shape=null;
    if(!rects.length && !circles.length && lines.length===3 && lines.every(([x,y,xx,yy])=>near(y,yy,.4) && Math.abs(xx-x)>=12)) {
      const ys=lines.map(l=>l[1]).sort((a,b)=>a-b);
      if(near(ys[0],5,2) && near(ys[1],12,2) && near(ys[2],19,2))shape='menu';
    }
    if(!rects.length && circles.length===1 && lines.length===1) {
      const [x,y,r]=circles[0],[a,b,c,d]=lines[0];
      if(near(x,10,2) && near(y,10,2) && near(r,7,2) && near(a,15,2) && near(b,15,2) && near(c,21,2) && near(d,21,2))shape='search';
    }
    if(!lines.length && !circles.length && rects.length===4 &&
       [[2,2],[13,2],[2,13],[13,13]].every(([x,y])=>rects.some(([a,b,w,h])=>near(a,x,2)&&near(b,y,2)&&near(w,8,2)&&near(h,8,2)))) shape='grid';
    if(!rects.length && !circles.length && lines.length===2){
      const [[a,b,c,d],[cc,dd,e,f]]=lines;
      if(near(c,cc,.2) && near(d,dd,.2) && near(a,e) && near(b,4,2) && near(d,12,2) && near(f,20,2)){
        if(near(a,8,2) && near(c,16,2))shape='forward';
        if(near(a,16,2) && near(c,8,2))shape='back';
      }
    }
    return shape ? {width:24,height:24,mask:masks[shape]} : null;
  }
  function optionCaption(value) {
    const option=words(value);
    const names={all:'All','all subjects':'All','all types':'All',science:'Science',math:'Math',mathematics:'Math',
      ela:'Language arts','language arts':'Language arts','social studies':'Social studies',primary:'Primary',elementary:'Primary',
      secondary:'Secondary',newest:'Newest','newest first':'Newest',oldest:'Oldest','oldest first':'Oldest'};
    if(Object.hasOwn(names,option))return names[option];
    const grade=/^(?:grade )?(k|[1-9]|1[0-2])$/.exec(option);
    if(grade)return 'Grade '+grade[1].toUpperCase();
    const material=caption(value);
    if(['Videos','Worksheets','Activities','Lessons','Presentations'].includes(material))return material;
    return null;
  }
  function getForm(field,replacement) {
    const form=field.form;
    if(!form || lower(form.method)!=='get' || (form.target && form.target!=='_self') || form.closest(actions) ||
       form.querySelector('input[type=password],input[type=file],input[type=email],[formaction]'))return null;
    const url=urlFor(form.action || location.href);
    if(!url)return null;
    for(const f of form.elements){
      if(f.disabled || ['button','submit','reset'].includes(f.type))continue;
      if(!f.name || !/^(?:q|query|search|keyword|topic|subject|format|type|level|category|filter|grade|sort|lang|language)$/i.test(f.name) ||
         f.closest(hiddenArea) || f.matches('[readonly],input[type=hidden]') || blockedContext(f))return null;
      if(f===field){url.searchParams.set(f.name,replacement);continue;}
      if(f.tagName==='SELECT' && !f.multiple && optionCaption(f.selectedOptions?.[0]?.label || ''))url.searchParams.set(f.name,f.value);
      else if(f.tagName==='INPUT' && ['text','search'].includes(f.type) && !f.value)continue;
      else return null;
    }
    return urlFor(url.href)?.href || null;
  }
  const selectable=/^(?:(?:filter|browse|select)(?: by)? )?(?:subject|format|type|level|category|grade(?: level)?|language|sort(?: by)?|topics?)s?$/i;
  let needsTakeover=false;
  function describe(el) {
    if(blockedContext(el) || el.closest(actions) || el.matches('[download],[ping],[formaction]') ||
       el.getAttributeNames().some(attr=>/^on/i.test(attr)))return null;
    const bbox=geometry(el);
    if(!bbox)return null;
    const raw=nameOf(el),name=words(raw),nav=!!el.closest('nav,[role=navigation],[role=tablist]'),inForm=!!(el.form || el.closest('form'));
    const visibleName=words(el.innerText);
    if(raw.length>180 || secret.test(raw) || restricted.test(name.replace(/\bgrade level\b/g,'')) || mutation.test(name) ||
       restricted.test(visibleName.replace(/\bgrade level\b/g,'')) || mutation.test(visibleName))return null;
    let label=caption(raw),relevance=0,kind,role,visual,details,options,href,publicOptions;
    const unlabeledArt=!raw && nav && el.querySelector('svg,canvas,img');
    if(el.matches('a[href]')) {
      if(inForm || (el.target && el.target!=='_self') || el.matches('[role]:not([role=link]):not([role=menuitem])'))return null;
      href=urlFor(el.href)?.href;
      if(!href || href===location.href)return null;
      kind='link';role='link';
      if(!label && raw && el.closest('main,article,[role=main]') &&
          (el.closest('article,[role=listitem]') || /(?:lesson|resource|activity|exercise|video|module|topic|worksheet|catalog|library|material)/i.test(new URL(href).pathname))) {
        relevance=match(raw);label=relevance ? 'Matching resource':'Teaching resource';
      }
    } else if(el.matches('summary') && el.parentElement?.tagName==='DETAILS' && el.parentElement.querySelector('summary')===el && !inForm){
      kind='button';role='disclosure';details=el.parentElement;label=label || 'Open section';
    } else if(!inForm && el.matches('button,[role=button],[role=tab]')){
      const panelId=el.getAttribute('aria-controls');
      if(!panelId || /\s/.test(panelId)){if(unlabeledArt)needsTakeover=true;return null;}
      details=document.getElementById(panelId);
      if(!details || blockedContext(details) || el.contains(details) || details.contains(el) || details.querySelector('input[type=password]'))return null;
      if(el.getAttribute('role')==='tab' && el.closest('[role=tablist]') && details.getAttribute('role')==='tabpanel' &&
         (!details.getAttribute('aria-labelledby') || details.getAttribute('aria-labelledby')===el.id)){kind='button';role='tab';}
      else if(el.matches('[aria-expanded=true],[aria-expanded=false]')){kind='button';role='disclosure';}
      else return null;
      if(raw)label=label || 'Open section';
    } else if(el.matches('input[type=search],input[type=text],input:not([type])')) {
      if(!query && el.type==='search' && el.form && getForm(el,''))needsTakeover=true;
      if(!query || !el.form || !/^(?:q|query|search|keyword)$/i.test(el.name) ||
         !(el.type==='search' || el.form.getAttribute('role')==='search' || /^(?:site )?search|find (?:resources|lessons)/i.test(raw)) ||
         !getForm(el,query))return null;
      kind='search';role='searchbox';label='Search site';
    } else if(el.tagName==='SELECT' && !el.multiple && selectable.test(name) && el.form && el.options.length<=100) {
      options=[];
      for(const o of el.options) {
        if(!o.value || o.disabled || o.parentElement?.disabled || !o.label)continue;
        if(secret.test(o.label) || restricted.test(words(o.label))) return null;
        const publicLabel=optionCaption(o.label);
        if(!publicLabel)continue;
        if(getForm(el,o.value))options.push({el:o,ref:ref(o,'o'),label:publicLabel,relevance:match(o.label)});
        if(options.length>=18)break;
      }
      if(!options.length)return null;
      publicOptions=options.map(({ref,label,relevance})=>({ref,label,relevance}));
      kind='select';role='combobox';label='Select filter';
    } else return null;
    if(!label && !raw && (nav || role==='disclosure') && el.querySelector('svg')){
      visual=icon(el);
      if(visual)label='Navigation icon';
      else needsTakeover=true;
    }
    if(!label){if(unlabeledArt)needsTakeover=true;return null;}
    const enabled=!el.matches(':disabled,[readonly],[aria-disabled=true]') && !el.closest('[aria-disabled=true]');
    const control={ref:ref(el),kind,role,label,enabled,bbox,relevance,...(publicOptions && {options:publicOptions}),...(visual && {visual})};
    const signature=JSON.stringify([href,raw,role,details?.id,options?.map(o=>[o.ref,o.el.value,o.el.label]),
      el.form?.action,el.form?.method,el.name,kind==='search'?getForm(el,query):undefined,visual?.mask,
      visual ? ['x','y','width','height'].map(k=>Math.round(el.getBoundingClientRect()[k])) : null]);
    return {el,control,signature,href,options,details};
  }

  const rootScroll=document.scrollingElement;
  function scrollEntry(el,direction){
    if(!el || blockedContext(el))return null;
    const root=el===rootScroll;
    const bbox=root ? {x:0,y:0,w:10,h:10} : geometry(el);
    if(!bbox || (!root && !/auto|scroll/.test(getComputedStyle(el).overflowY)) || el.clientHeight<80)return null;
    if(direction==='up' ? el.scrollTop<2 : el.scrollHeight-el.clientHeight-el.scrollTop<2)return null;
    return {el,direction,signature:direction,control:{kind:'scroll',role:'scroll',ref:ref(el,direction),
      label:direction==='up'?'Scroll up':'Scroll down',enabled:true,bbox,relevance:0}};
  }
  if(mode==='observe'){
    const entries=[];
    const selector='a[href],summary,button,[role=button],[role=tab],input[type=search],input[type=text],input:not([type]),select';
    let visuals=0;
    for(const el of document.querySelectorAll(selector)){
      const item=describe(el);
      if(item && (!item.control.visual || visuals++<8))entries.push(item);
    }
    const scrolling=[];
    const roots=[rootScroll,...document.querySelectorAll('main,[role=main],[role=region],article,nav')];
    for(const el of new Set(roots))for(const direction of ['down','up']){
      const candidate=scrollEntry(el,direction);
      if(candidate && scrolling.length<4)scrolling.push(candidate);
    }
    entries.sort((a,b)=>b.control.relevance-a.control.relevance);
    const visible=entries.slice(0,24-scrolling.length).concat(scrolling);
    state.entries=new Map(visible.map(item=>[item.control.ref,item]));
    state.revision=data.revision;state.href=location.href;state.query=query;state.command=sourceText;
    globalThis.__luliaGeneralAgent=state;
    const topicMatched=terms.length>0 && [...document.querySelectorAll('main h1,article h1,[role=main] h1,main [role=heading][aria-level="1"]')]
      .some(h=>!blockedContext(h) && geometry(h) && match(h.innerText)>=Math.min(terms.length,2));
    return {controls:visible.map(item=>item.control),topicMatched,hasSearchTopic:!!query,needsTakeover};
  }
  if(prior!==state || state.revision!==data.revision || state.href!==location.href)return fail();
  const action=data.action || {},entry=state.entries.get(action.ref);
  if(!entry?.control.enabled)return fail();
  // The command is captured on observation. It need not be transmitted again to
  // the browser for actor calls, and a model cannot substitute a search string.
  if(data.command && state.command!==sourceText || data.topic && state.command!==sourceText)return fail();
  const fresh=entry.direction ? scrollEntry(entry.el,entry.direction) : describe(entry.el);
  if(!fresh?.control.enabled || fresh.signature!==entry.signature || fresh.details!==entry.details ||
      (entry.control.visual && JSON.stringify(entry.control.bbox)!==JSON.stringify(fresh.control.bbox)))return fail();
  const {el,control,details}=fresh;
  if(action.kind==='open' && control.kind==='link')return {navigate:fresh.href};
  if(action.kind==='fill' && control.kind==='search' && state.query &&
     (!action.value || lower(action.value)===state.query)){
    const dest=getForm(el,state.query);
    return dest ? {navigate:dest}:fail();
  }
  if(action.kind==='select' && control.kind==='select'){
    const approved=entry.options.find(o=>o.ref===action.option);
    const current=fresh.options.find(o=>o.el===approved?.el && o.ref===action.option);
    const dest=current && getForm(el,current.el.value);
    return dest ? {navigate:dest}:fail();
  }
  if(action.kind==='scroll' && control.kind==='scroll'){
    const before=el.scrollTop, amount=Math.max(70,Math.floor(el.clientHeight*0.8));
    el.scrollBy({top:entry.direction==='up'?-amount:amount,behavior:'instant'});
    return Math.abs(el.scrollTop-before)>1 ? {changed:true}:fail();
  }
  if(action.kind==='click' && control.kind==='button'){
    if(el.tagName==='SUMMARY'){const before=details.open;details.open=!before;return {changed:details.open!==before};}
    const attr=control.role==='tab'?'aria-selected':'aria-expanded', before=el.getAttribute(attr);
    if(control.role==='tab' && before==='true')return fail();
    el.click();
    for(let n=0;n<6;n++){
      if (fingerprint && !safe?.isCurrent(fingerprint)) return {safetyChanged:true};
      if(el.isConnected && el.getAttribute(attr)!==before)return {changed:true};
      await new Promise(resolve=>setTimeout(resolve,45));
    }
  }
  return fail();
}
