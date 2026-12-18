import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

// Verify the pixels Chrome displays, including the mark inside the closed shadow root.
export async function verifyReaderLogo(page, build) {
  const manifest = JSON.parse(readFileSync(join(build, 'manifest.json')));
  const images = { header: await page.locator('lulia-video-picker').screenshot() };
  for (const name of new Set([...Object.values(manifest.icons), ...Object.values(manifest.action.default_icon)])) {
    images[name] = readFileSync(join(build, name));
  }
  // Use the dashboard's rendered BrandMark palette so a future rebrand triggers this check.
  const css = readFileSync(new URL('../../dashboard/src/app/cabinet-shell.css', import.meta.url), 'utf8');
  const colors = await page.evaluate(css => {
    const host = document.createElement('div');
    const root = host.attachShadow({ mode: 'closed' });
    root.innerHTML = '<style>' + css + '</style><span class="cabinet-books"><i></i><i></i><i></i></span>';
    document.body.append(host);
    const colors = [...root.querySelectorAll('i')].map(el => getComputedStyle(el).backgroundColor);
    host.remove();
    return colors;
  }, css);
  for (const [name, png] of Object.entries(images)) {
    const books = await page.evaluate(async ({ data, header, colors }) => {
      const img = new Image();
      img.src = 'data:image/png;base64,' + data;
      await img.decode();
      const canvas = document.createElement('canvas');
      canvas.width = img.width;
      canvas.height = header ? 54 : img.height;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(img, 0, 0);
      const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      return colors.map(color => {
        for (let i = 0; i < pixels.length; i += 4) {
          const rgb = `rgb(${pixels[i]}, ${pixels[i + 1]}, ${pixels[i + 2]})`;
          if (rgb === color && pixels[i + 3] === 255) {
            return { x: (i / 4) % canvas.width, y: Math.floor(i / 4 / canvas.width) };
          }
        }
      });
    }, { data: png.toString('base64'), header: name === 'header', colors });
    assert.ok(books.every(Boolean), name + ' displays all three dashboard book colors');
    const [a, b, c] = books;
    assert.ok(a.x < b.x && b.x < c.x && a.y > b.y && b.y > c.y, name + ' has rising books');
  }
}
