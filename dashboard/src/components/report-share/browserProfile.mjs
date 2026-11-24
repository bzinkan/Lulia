export function reportShareProfile(browser, surface) {
  if (surface !== 'browser' && surface !== 'window') return null;
  const agent = browser?.userAgent ?? '';
  if (browser?.userAgentData?.mobile || /Android|Mobile|iPhone|iPad|iPod/i.test(agent) || browser?.brave) return null;

  let platform;
  if (/Windows NT/.test(agent)) platform = 'windows';
  else if (/CrOS/.test(agent)) platform = 'chromeos';
  else if (/Macintosh/.test(agent) && !(browser?.maxTouchPoints > 1)) platform = 'macos';
  else if (/Linux/.test(agent)) platform = 'linux';
  if (!platform || /OPR\/|Vivaldi\//.test(agent)) return null;

  if (/Edg\//.test(agent)) return 'edge:' + platform + ':' + surface;
  if (/Chrome\//.test(agent)) return 'chrome:' + platform + ':' + surface;
  if (/Firefox\//.test(agent)) return 'firefox:' + platform + ':' + surface;
  if (platform === 'macos' && /Version\/.*Safari\//.test(agent)) return 'safari:macos:' + surface;
  return null;
}
