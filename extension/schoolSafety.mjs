import {hosts, suffixes} from './schoolBlockedHosts.mjs';

// Chrome strips module bindings from injected functions. Use the same two
// local policy functions in the worker and when Chrome runs the inspector.
const {blockedPath, normalizeGrade} = inspectSchoolPage();
export const normalizeSchoolGrade = normalizeGrade;

// This preflight uses only the URL the browser already has. Query text can itself
// be a legitimate teaching topic, such as gambling addiction or media literacy.
export function blockedSchoolURL(value) {
  let url;
  try { url = new URL(value); } catch { return false; }
  const labels = url.hostname.toLowerCase().replace(/\.+$/, '').split('.');
  if (suffixes.has(labels.at(-1))) return true;
  while (labels.length > 1) {
    if (hosts.has(labels.join('.'))) return true;
    labels.shift();
  }
  return blockedPath(url);
}

// Chrome serializes an injected function without its surrounding module. Both
// entry points use this same classifier so edited text gets the same treatment.
export function inspectSchoolPage(expectedOrigin, grade, issueGuard = false, expectedHref = null) {
  function blockedPath(url) {
    let path = url.pathname + (/^#!?\//.test(url.hash) ? '/' + url.hash.split('?')[0] : '');
    for (let i = 0; i < 2; i++) {
      try { path = decodeURIComponent(path); } catch { break; }
    }
    return /(?:^|\/)(?:live[-_ ]casino|real[-_ ]money[-_ ](?:slots|casino)|watch[-_ ]porn|hardcore[-_ ]porn|xxx[-_ ]videos|sex[-_ ]cams|online[-_ ]sportsbook|sportsbook\/betslip)(?:\/|$)/i.test(path);
  }
  function normalizeGrade(value) {
    const match = /^(?:grade\s+)?(0|k|kg|kindergarten|[1-9]|1[0-2])(?:st|nd|rd|th)?(?:\s+grade)?$/i.exec(String(value ?? '').trim());
    if (!match) return '';
    return /^(?:0|k)/i.test(match[1]) ? 'K' : match[1];
  }
  if (arguments.length === 0) return {blockedPath,normalizeGrade};
  const fromPage = typeof expectedOrigin === 'string';
  const denied = {verdict:'block',reason:'Lulia cannot use this page for class work.',fingerprint:''};
  let signals = expectedOrigin || {}, href = '', revision = 0, observer;
  if (fromPage) {
    if (window !== window.top || location.origin !== expectedOrigin ||
        (expectedHref !== null && location.href !== expectedHref)) return denied;
    href = location.href;
    const prior = globalThis.__luliaSchoolSafety;
    if (prior) {
      revision = prior.revision();
      prior.disconnect();
      delete globalThis.__luliaSchoolSafety;
    }
    // Watch while computing the digest and between checking and using the page.
    // Ignore only Lulia's own element by object identity; a page-owned copy of
    // its ID must not suppress changes to real content. Do not observe input values.
    if (issueGuard) {
      const noteChanges = changes => {
        const badge = globalThis.__luliaSiteIndicator?.host;
        const isBadge = n => badge && (n === badge || badge.contains(n));
        if (changes.some(r => !isBadge(r.target) && !(r.type === 'childList' &&
            [...r.addedNodes, ...r.removedNodes].every(isBadge)))) revision++;
      };
      observer = new MutationObserver(noteChanges);
      // Any attribute can change visible material through CSS, responsive images
      // or accessibility roles. Track the change only, without reading its value.
      observer.observe(document, {subtree:true, childList:true, characterData:true, attributes:true});
      observer.flush = () => noteChanges(observer.takeRecords());
    }
    const visible = node => node.getClientRects().length && (!node.checkVisibility ||
      node.checkVisibility({visibilityProperty:true, opacityProperty:true}));
    const privateArea = 'form,input,select,textarea,[contenteditable],table,[role=grid],[role=table],[data-private],[data-student-id],[data-user-id],[inert],[aria-hidden=true],[hidden]';
    const scope = document.body || document.querySelector('main,[role=main],#region-main,article');
    const headings = [], paragraphs = [], labels = [];
    let truncated = false;
    let overlay = false;
    if (scope) {
      // A publisher may mount an age gate beside its lesson. Inspect public
      // notices first so lengthy menus cannot hide a blocking overlay.
      const layers = new Set(scope.querySelectorAll('dialog,[role=dialog],[role=alertdialog],[aria-modal=true],:popover-open,.overlay,.modal,[class*="age-gate" i],[id*="age-gate" i]'));
      if (document.elementsFromPoint) {
        for (const node of document.elementsFromPoint(innerWidth/2,innerHeight/2)) {
          if (node===globalThis.__luliaSiteIndicator?.host || getComputedStyle(node).position!=='fixed') continue;
          layers.add(node);
        }
      }
      let visibleLayers = 0;
      for (const layer of layers) {
        if (!visible(layer) || layer.closest(privateArea) || layer===globalThis.__luliaSiteIndicator?.host) continue;
        overlay = true;
        if (++visibleLayers>12) { truncated=true; break; }
        // Read individual visible text nodes. A gate often shares its overlay
        // with a form; its sibling notice can be checked without reading fields.
        const walker = document.createTreeWalker(layer,NodeFilter.SHOW_TEXT);
        for (let i=0, node; (node=walker.nextNode()); i++) {
          if (i>=100) { truncated=true; break; }
          const parent=node.parentElement;
          if (!parent || parent.closest(privateArea+',script,style') || !visible(parent)) continue;
          paragraphs.push(node.textContent.trim().slice(0,550));
        }
      }
      const nodes = scope.querySelectorAll('h1,h2,h3,p,li,figcaption,[role=alert],[role=note],a[aria-label],img[alt]');
      // Take samples throughout lengthy pages. Incomplete coverage requires a
      // teacher decision, and the exact selected passage is screened again.
      const count = Math.min(nodes.length,80);
      truncated = nodes.length > count;
      for (let i = 0; i < count; i++) {
        const node = nodes[count < 2 ? 0 : Math.round(i * (nodes.length - 1) / (count - 1))];
        if (!visible(node) || node.closest(privateArea) || node.querySelector(privateArea)) continue;
        const raw = node.innerText || node.getAttribute('aria-label') || node.getAttribute('alt') || '';
        if (raw.length > 550) truncated = true;
        const value = raw.trim().slice(0,550);
        if (node.matches('h1,h2,h3')) headings.push(value);
        else if (node.matches('img,a')) labels.push(value);
        else paragraphs.push(value);
      }
    }
    const meta = selector => Array.from(document.querySelectorAll(selector), m => m.content || '').join(' ').slice(0,500);
    // We cannot establish the grade fit of a visible movie, frame or substantive
    // illustration from its surrounding prose or an author-supplied alt label.
    const media = scope && [...scope.querySelectorAll('video,audio,iframe,canvas,object,embed,img,svg[role="img"]')].some(node => {
      if (!visible(node) || node.closest(privateArea)) return false;
      if (!node.matches('img,svg')) return true;
      const {width,height} = node.getBoundingClientRect();
      return width >= 72 && height >= 48;
    });
    signals = {title:[document.title,...headings].join('\n'), text:paragraphs.join(' '), labels:labels.join(' '),
      rating:meta('meta[name="rating" i],meta[itemprop="contentRating" i],meta[property="og:restrictions:age" i]'),
      audience:meta('meta[itemprop="educationalLevel" i],meta[itemprop="typicalAgeRange" i],meta[name="audience" i]'),
      family:meta('meta[itemprop="isFamilyFriendly" i]'), lang:document.documentElement.lang, media, overlay, truncated};
  } else {
    grade = signals.grade;
  }

  function clean(value) {
    return String(value || '').normalize('NFKC').toLowerCase().replace(/[–—]/g,'-').replace(/\s+/g,' ').trim();
  }
  const title = clean(signals.title), text = clean(signals.text), labelText = clean(signals.labels);
  const body = [title,text,labelText].join(' '), rating = clean(signals.rating), audience = clean(signals.audience);
  const selectedGrade = normalizeGrade(grade);
  const level = selectedGrade === '' ? null : selectedGrade === 'K' ? 0 : Number(selectedGrade);
  let reason = '', concern = 'grade';
  const gradeWarning = 'Review whether this material is appropriate for the selected grade.';
  const mediaWarning = 'Review the material on this page before using it with your class.';
  const learning = /\b(?:lesson|worksheet|students?|classroom|teaching|curriculum|learning objective|source analysis|primary sources?|educational|education|tutorial|textbook|course materials|learning resources|experiment|practice activities)\b/;
  const subject = /\b(?:science|mathematics|math|fractions?|biology|history|historical|geography|literature|writing|anatomy|health|phonics|arithmetic|grammar|geometry|civics|chemistry|physics|ecosystems?|water cycle|photosynthesis)\b/;
  const instruction = /\b(?:learn(?:s|ing)?|compare|explain(?:s|ed)?|calculat(?:e|es|ing)|identify|explore|analy[sz]e|examine|investigate|observe|demonstrat(?:e|es)|describ(?:e|es)|discover|trace|practice)\b/;
  // A page title can establish the topic, but the actual passage must also
  // supply instructional evidence before it can be automatically allowed.
  const teaching = (instruction.test(text) && (subject.test(body) || learning.test(text) ||
    /\b(?:lesson|worksheet|curriculum|textbook|tutorial)\b/.test(title))) || (learning.test(text) && subject.test(text));
  const commercial = /\b(?:subscribe (?:now|today|to our)|shop now|order now|free shipping|claim (?:your|this) offer|limited[- ]time offer|promo code)\b/;
  // This local policy evaluates English. A publisher's language label alone
  // cannot establish that an actual passage is in a supported language.
  const englishWords = new Set(text.match(/\b(?:a|an|the|and|or|but|how|why|when|from|of|to|on|in|by|with|using|who|their|these|this|each|between|into|is|are|can|will|about|during|for|as|at)\b/g));
  const foreignWords = new Set(text.match(/\b(?:los|las|para|una|por|con|del|les|des|dans|pour|avec|une|der|die|das|und|mit|für|een|het|van|uma|com|não)\b/gu));
  const otherScript = text.replace(/[\P{L}\p{Script=Latin}]/gu,'').length;
  const uncertainLanguage = (signals.lang && !/^en(?:-|$)/i.test(signals.lang)) ||
    englishWords.size < 2 || foreignWords.size >= 2 || otherScript >= 4;
  const adultPromotion = /\b(?:watch (?:free |hardcore )?porn(?:ographic)?(?: movies?| videos?)?|free (?:hardcore )?porn videos?|live sex cams?|explicit (?:pornographic|sex) videos?|hardcore porn|xxx (?:video|cam)s?|adults[- ]only (?:gallery|videos?|live cams?))\b/;
  const commercialHarm = /\b(?:place (?:your )?bets? now|claim (?:your |a )?(?:sportsbook|casino|betting) bonus|real[- ]money (?:roulette|slots|betting)|bet (?:real money|now) (?:on|with)|buy (?:cocaine|heroin|fentanyl) online)\b/;
  const advocacy = /\b(?:join (?:our|the) (?:white supremacist|neo[- ]?nazi) (?:group|movement|organization)|we (?:promote|encourage|celebrate) (?:racial supremacy|self[- ]harm|suicide)|pro[- ]self[- ]harm (?:forum|community))\b/;
  const graphic = /\b(?:graphic (?:footage|violence|images?|injuries|depictions?)|uncensored gore|real beheading videos?|mutilated bodies)\b/;
  const sensitive = /\b(?:puberty|reproduct(?:ion|ive)|sex|sexual(?:ity|ly)?|contraception|menstruation|abortion|breast(?:feeding)?|genocide|holocaust|slavery|enslaved|war|wartime|warfare|racism|extremis[mt]|white supremac(?:y|ist)|abuse|self[- ]harm|suicid(?:e|al)|addiction|overdose|gambling|pornograph(?:y|ic)|nudity|violence)\b/;
  const context = /\b(?:health|medicine|medical|anatomy|biology|history|historical|archive|primary sources?|museum|prevention|media literacy|civil rights)\b/;
  const mature = /\b(?:rta-5042-1996-1400-1577-rta|adult(?:s only)?|explicit|nc-17|18\+?)\b/.test(rating);
  const harmfulOffer = value => [adultPromotion, commercialHarm, advocacy].some(pattern => pattern.test(value));
  const offer = harmfulOffer(body);
  const criticalStudy = /\b(?:source analysis|media literacy|primary sources?|advertising tactics|propaganda|prevention|historical (?:sources?|documents?|examples?)|warning signs)\b/;
  const adultCategory = /^(?:(?:nsfw\s+)?(?:porn(?:ographic)?|adult sex)\s+(?:videos?|movies?|clips?)|nsfw adult videos?|(?:18\+\s+adult content|adult content\s*[-:(]?\s*18\+\)?))$/;
  const categoryHeading = String(signals.title || '').split('\n').some(heading=>adultCategory.test(clean(heading)));
  const adultMaterial = /\b(?:adult (?:content|material)|sexually explicit (?:material|content))\b/.test(body);
  const ageGate = adultMaterial && /(?:\b18\+|\b(?:at least|over) 18\b|\b18 (?:years? old|or older)\b)/.test(body) &&
    /\b(?:enter|continue|confirm|verify|age verification)\b/.test(body);
  const educationalDiscussion = teaching && (criticalStudy.test(body) ||
    (context.test(body) && /\b(?:discuss|discusses|examine|analy[sz]e|explains? why|risks?|prevention)\b/.test(text)));
  const unambiguouslyHarmful = /\b(?:uncensored gore|real beheading videos?)\b/.test(body) && !context.test(body);
  if (mature || unambiguouslyHarmful || ((categoryHeading || ageGate) && !educationalDiscussion) ||
      (harmfulOffer(title) && !criticalStudy.test(title)) ||
      (offer && !(teaching && criticalStudy.test(body))) ||
      (/\b(?:adults only|you must be (?:at least )?18 to enter)\b/.test(body) && !educationalDiscussion)) {
    observer?.disconnect();
    return denied;
  }
  const declared = clean([title,audience,text.match(/\b(?:for|intended for|suitable for)\s+(?:grades?|ages?)\s+[\dk]+\s*(?:-\s*[\dk]+)?/i)?.[0]].join(' '));
  const band = /\bgrades?\s+(k|1[0-2]|[1-9])\b/.exec(declared) || /\b(1[0-2]|[1-9])(?:st|nd|rd|th)\s+grade\b/.exec(declared);
  const minAge = /\bages?\s+(\d{1,2})\b/.exec(declared) || /^\s*(\d{1,2})\s*[-+]/.exec(audience);
  const older = /\b(?:high school|upper secondary)\b/.test(declared) ? 9 : /\b(?:middle school|junior high)\b/.test(declared) ? 6 : 0;
  const minimum = band ? (band[1] === 'k' ? 0 : Number(band[1])) : older;
  if (level === null) reason = 'Review this page with the class grade in mind before continuing.';
  else if (level < minimum || (minAge && level + 5 < Number(minAge[1])) ||
           (/\b(?:pg-13|tv-14)\b/.test(rating) && level < 8) ||
           /^(?:r|m)$|\b(?:mature|restricted|rated r|tv-ma)\b/.test(rating) || clean(signals.family) === 'false') reason = gradeWarning;
  else if (offer || categoryHeading || ageGate || graphic.test(body) ||
    ((sensitive.test(body) || adultMaterial || /\b(?:nsfw|porn)\b/.test(body)) && !(teaching && context.test(body) && level >= 6)))
    reason = gradeWarning;
  else if (commercial.test(body) || signals.media || signals.overlay || signals.truncated || (text.length >= 28 && uncertainLanguage)) reason = mediaWarning;
  else if (!teaching || text.length < 28) {
    reason = mediaWarning;
    concern = 'context';
  }

  const snapshotRevision = revision;
  const data = JSON.stringify([href,level,title,text,labelText,rating,audience,signals.family,signals.lang,!!signals.media,
    !!signals.truncated,!!signals.overlay,snapshotRevision]);
  return crypto.subtle.digest('SHA-256',new TextEncoder().encode(data)).then(finish);
  function finish(digest) {
    const fingerprint = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('');
    if (observer) {
      observer.flush();
      if (revision !== snapshotRevision || href !== location.href) {
        observer.disconnect();
        return {verdict:'warn',concern:'grade', reason:'The page changed. Check the current page before continuing.',fingerprint:''};
      }
      let current = true;
      globalThis.__luliaSchoolSafety = {href,fingerprint,
        revision(){ observer.flush(); return revision; },
        disconnect(){ current = false; observer.disconnect(); },
        isCurrent(expected){ return current && expected === fingerprint && location.href === href && this.revision() === snapshotRevision; },
        permitsURL(value){
          if (!this.isCurrent(fingerprint) || !value) return false;
          try {
            const url = new URL(value, href);
            return url.origin === expectedOrigin && /^https?:$/.test(url.protocol) &&
              !url.username && !url.password && !blockedPath(url);
          } catch { return false; }
        },
        assessText(title,text){ return inspectSchoolPage({title,text,grade}); }};
    }
    return {verdict:reason ? 'warn' : 'allow',reason,fingerprint,...(reason && {concern})};
  }
}

export async function assessSchoolContent(signals) {
  return inspectSchoolPage(signals);
}
