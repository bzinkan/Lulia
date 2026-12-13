// With Playwright available, run node scripts/smoke-homepage.mjs http://localhost:3001
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)('playwright');
const home = new URL('/', process.argv[2]);
const browser = await chromium.launch({ executablePath: process.env.CHROME_BINARY || undefined, headless: true });

try {
  for (const width of [390, 1366]) {
    const page = await browser.newPage({ viewport: { width, height: 800 } });
    await page.goto(home.href, { waitUntil: 'networkidle' });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    assert.equal(await page.getByRole('link', { name: 'Sign in' }).getAttribute('href'), '/login');
    assert.equal(await page.getByRole('link', { name: 'Get started free' }).first().getAttribute('href'), '/login?mode=register');

    assert.equal(await page.locator('a[href="#sample"]').count(), 1);
    const sample = page.getByRole('link', { name: 'Sample worksheet' });
    await sample.click();
    await page.waitForURL(new URL('#sample', home).href);
    await page.getByRole('tab', { name: 'Student copy' }).focus();
    for (const [key, id] of [['ArrowRight', 'key'], ['End', 'ink'], ['Home', 'student']]) {
      await page.keyboard.press(key);
      const image = page.getByRole('tabpanel').locator(`img[src="/samples/water-cycle-${id}.webp"]`);
      await image.evaluate(img => img.decode());
      assert.equal(await page.getByRole('tab', { selected: true }).evaluate(el => el === document.activeElement), true);
    }

    const enlarge = page.getByRole('button', { name: 'Enlarge worksheet' });
    await enlarge.click();
    const dialog = page.getByRole('dialog');
    await dialog.waitFor();
    if (width === 390) {
      await dialog.getByRole('button', { name: 'Fit width' }).click();
      assert.ok((await dialog.locator('img').boundingBox()).width <= width);
    }
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(await enlarge.evaluate(el => el === document.activeElement), true);

    // A hash-only visit must also survive a trip through the App Router and Back.
    await page.getByRole('link', { name: 'Privacy' }).click();
    await page.waitForURL(new URL('/privacy', home).href);
    await page.goBack();
    await sample.waitFor();
    assert.equal(page.url(), new URL('#sample', home).href);
    await page.close();
    console.log(`Homepage passed at ${width}px`);
  }
} finally {
  await browser.close();
}
