// Read visible notices and, once per teacher-initiated session, a small public
// same-origin policy page. Policy text and URLs never enter the planning prompt.
export async function sitePolicy(origin, checkLink, fingerprint) {
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  if (location.origin!==origin || window!==window.top) return {error:'Reattach this teaching tab.'};
  const result = {read:true,write:true,reason:'',source:''};
  function inspect(text, source) {
    const sentences = String(text || '').replace(/\s+/g,' ').slice(0,60000).split(/[.!?](?:\s|$)|[;\n]/);
    for (const raw of sentences) {
      const sentence = raw.toLowerCase();
      if (!/\b(?:automated|automation|bots?|robots?|scrap(?:e|ers?|ing)|automatically)\b/.test(sentence) ||
          /\bnot\s+(?:(?:strictly|generally)\s+)?(?:prohibited|forbidden|disallowed)\b/.test(sentence) ||
          !/\b(?:prohibit(?:ed|s)?|forbid(?:den)?|disallow(?:ed)?|not allowed|may not|must not|do not|no (?:use of |use by )?(?:automated|automatic|automation|bots?|robots?|scrap)|not permitted|unauthorized)\b/.test(sentence)) continue;
      if (/\b(?:access|browse|browsing|read|collect|scrap(?:e|ers?|ing)|interact)\b/.test(sentence)) result.read=result.write=false;
      else if (/\b(?:submissions?|posting|post|submit|assign(?:ing|ments?)?|publishing|changes?|writes?|modifications?)\b/.test(sentence)) result.write=false;
      else if (/\b(?:use|bots?|robots?|automation|automated)\b/.test(sentence)) result.read=result.write=false;
      if (!result.read || !result.write) {
        result.reason = result.read ? 'This site restricts automated submissions. Reading and navigation remain available.' :
          'This site restricts automated access. Open it directly to continue.';
        result.source=source;
      }
    }
  }
  const notices = [...document.querySelectorAll('main p,article p,aside,footer,[role=alert],[role=note],.notice')]
    .filter(e=>e.getClientRects().length && !e.closest('form,table,[role=grid],[hidden]')).slice(0,60);
  inspect(notices.map(e=>e.innerText.slice(0,800)).join('. '),location.origin+location.pathname);
  if (!checkLink || !result.read) return result;
  const links = [...document.querySelectorAll('a[href]')].filter(a=>a.getClientRects().length &&
    /^(?:acceptable use(?: policy)?|terms(?: (?:of (?:service|use)|and conditions))?|automation policy|site policy)$/i.test(a.innerText.trim()));
  const urls = [...new Set(links.map(a=>a.href))].slice(0,3);
  if (checkLink===true) return {...result,policyLinks:urls};
  const unresolved=()=>({...result,read:false,write:false,reason:'Lulia could not check the linked site policy. Use the teaching site directly.',source:''});
  for (const url of checkLink) {
    if (!urls.includes(url) || !fingerprint || !globalThis.__luliaSchoolSafety?.permitsURL(url)) return unresolved();
    try {
      const response=await fetch(url,{credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(1600)});
      if (!response.ok || !/text\/(?:html|plain)/i.test(response.headers.get('content-type') || '') ||
          Number(response.headers.get('content-length'))>65536 || !response.body ||
          !globalThis.__luliaSchoolSafety?.permitsURL(response.url || url)) return unresolved();
      const reader=response.body.getReader(), decoder=new TextDecoder();
      let total=0, text='';
      for (;;) {
        const chunk=await reader.read();
        if (chunk.done) break;
        if (!globalThis.__luliaSchoolSafety?.isCurrent(fingerprint) || total+chunk.value.length>65536) { await reader.cancel(); return unresolved(); }
        total+=chunk.value.length; text+=decoder.decode(chunk.value,{stream:true});
      }
      text+=decoder.decode();
      // Avoid parsing embedded DOM resources from untrusted linked pages.
      const plain=text.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,' ').replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi,' ').replace(/<[^>]*>/g,' ');
      const checked=await globalThis.__luliaSchoolSafety.assessText('Site policy',plain);
      if (!['allow','warn'].includes(checked.verdict) || !globalThis.__luliaSchoolSafety.isCurrent(fingerprint)) return unresolved();
      inspect(plain,url);
      // A brief or uncertain policy can positively prohibit all access.
      // It cannot supply permission to continue on the site.
      if (result.read && checked.verdict==='warn' && checked.concern!=='context') return unresolved();
    } catch { return unresolved(); }
  }
  return result;
}
