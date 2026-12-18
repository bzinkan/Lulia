// Called by the extension service worker only. The content script supplies
// class context, never a roster, assignment, score or URL.
const prefix = 'optionc-class:v1:';
const life = 120 * 24 * 60 * 60 * 1000;
const fields = ['classId','label','school','year','term','section','account','end'];

async function digest(parts) {
  const data = new TextEncoder().encode(JSON.stringify(parts));
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)),
    b => b.toString(16).padStart(2,'0')).join('');
}

export async function classPreference({local,session}, {op,pair}, sender, now) {
  const unavailable = 'unavailable';
  if (!Number.isInteger(sender.tab?.id) || sender.frameId !== 0 || !sender.documentId) return unavailable;
  const url = new URL(sender.url);
  if (url.protocol !== 'https:' || url.port || !/(^|\.)optionc\.com$/.test(url.hostname) ||
      url.origin !== sender.origin) return unavailable;
  const grantKey = 'optionc-fill:' + sender.tab.id;
  const grant = (await session.get(grantKey))[grantKey];
  if (!grant || grant.documentId !== sender.documentId || grant.origin !== sender.origin ||
      !(grant.expires > now)) return unavailable;
  if (op === 'close') {
    await session.remove(grantKey);
    return 'closed';
  }
  if (op === 'clear') {
    const keys = Object.keys(await local.get(null)).filter(key => key.startsWith(prefix));
    if (keys.length) await local.remove(keys);
    return 'none';
  }
  if (!['lookup','remember','forget'].includes(op) || !pair ||
      Object.keys(pair).some(k => !fields.includes(k)) ||
      fields.some(k => typeof pair[k] !== 'string' || pair[k].length > 256 || /[\u0000-\u001f]/.test(pair[k]))) return unavailable;
  const [source,label,school,year,term,section,account,end] = fields.map(k => pair[k].normalize('NFKC').trim());
  if (!school || !term || !label || !/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(source)) return unavailable;
  const until = end ? Date.parse(end) : now + life;
  if (!(until > now)) return unavailable;
  const key = prefix + await digest(['source',source,url.origin,school,account,year,term]);
  const target = await digest(['target',label,section]);
  const strong = Boolean(section && account && year);
  if (op === 'forget') {
    await local.remove(key);
    return 'none';
  }
  if (op === 'remember') {
    await local.set({[key]:{target,strong,expires:Math.min(until,now+life)}});
  }
  const saved = (await local.get(key))[key];
  if (!saved) return 'none';
  if (!(saved.expires > now && saved.expires <= now + life)) {
    await local.remove(key);
    return 'none';
  }
  if (saved.target !== target || saved.strong !== strong) return 'different';
  return strong ? 'matched' : 'suggestion';
}

export async function pruneClassPreferences(local, now) {
  const expired = Object.entries(await local.get(null))
    .filter(([key,item]) => key.startsWith(prefix) && !(item?.expires > now))
    .map(([key]) => key);
  if (expired.length) await local.remove(expired);
}
