// Run node extension/reader/icons/render.mjs after installing dashboard dependencies.
// Reader's build uses the checked-in PNGs and doesn't require Sharp.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const sharp = createRequire(new URL('../../../dashboard/package.json', import.meta.url))('sharp');
const books = readFileSync(new URL('./books.svg', import.meta.url), 'utf8');
const icon = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">
  <rect width="40" height="40" rx="9" fill="#103c3c"/>
  <g transform="translate(8 3.5)">${books}</g>
</svg>`);
for (const size of [16, 32, 48, 128]) {
  const target = new URL(`./icon${size}.png`, import.meta.url);
  await sharp(icon).resize(size).png().toFile(fileURLToPath(target));
}
