import test from 'node:test';
import assert from 'node:assert/strict';
import { reportShareProfile } from '../src/components/report-share/browserProfile.mjs';

test('desktop rollout profiles distinguish browser, platform and surface', () => {
  const agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/150.0.0.0 Safari/537.36';
  assert.equal(reportShareProfile({ userAgent: agent }, 'browser'), 'chrome:windows:browser');
  assert.equal(reportShareProfile({ userAgent: agent + ' Edg/150.0.0.0' }, 'window'), 'edge:windows:window');
  assert.equal(reportShareProfile({ userAgent: 'Mozilla/5.0 (X11; CrOS x86_64 16181.0.0) Chrome/150.0.0.0' }, 'browser'), 'chrome:chromeos:browser');
  assert.equal(reportShareProfile({ userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/26.0 Safari/605.1.15' }, 'window'), 'safari:macos:window');
  assert.equal(reportShareProfile({ userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:150.0) Gecko/20100101 Firefox/150.0' }, 'window'), 'firefox:windows:window');
});

test('whole-screen, mobile, and unidentified sessions cannot match a live rollout profile', () => {
  const mac = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/26.0 Safari/605.1.15';
  assert.equal(reportShareProfile({ userAgent: mac }, 'monitor'), null);
  assert.equal(reportShareProfile({ userAgent: mac, maxTouchPoints: 5 }, 'window'), null);
  assert.equal(reportShareProfile({ userAgent: 'Mozilla/5.0 (Android 16) Chrome/150.0.0.0' }, 'window'), null);
  assert.equal(reportShareProfile({ userAgent: '' }, 'browser'), null);
});
