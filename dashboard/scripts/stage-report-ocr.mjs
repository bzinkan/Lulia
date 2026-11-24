import { copyFile, mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const resolve = createRequire(import.meta.url).resolve;
const appRoot = fileURLToPath(new URL('../', import.meta.url));
const destination = join(appRoot, 'public', 'report-ocr');
const tesseract = dirname(resolve('tesseract.js/package.json'));
const core = dirname(resolve('tesseract.js-core/package.json', { paths: [tesseract] }));
const language = dirname(resolve('@tesseract.js-data/eng/package.json'));
const assets = [
  [join(tesseract, 'dist', 'worker.min.js'), 'worker.min.js'],
  [join(core, 'tesseract-core-lstm.wasm.js'), 'tesseract-core-lstm.wasm.js'],
  [join(core, 'tesseract-core-simd-lstm.wasm.js'), 'tesseract-core-simd-lstm.wasm.js'],
  [join(tesseract, 'LICENSE.md'), 'LICENSE-TESSERACT.md'],
  [join(core, 'LICENSE'), 'LICENSE-TESSERACT-CORE'],
  [join(language, '4.0.0_best_int', 'eng.traineddata.gz'), 'eng.traineddata.gz'],
];

await mkdir(destination, { recursive: true });
await Promise.all(assets.map(([source, filename]) => copyFile(source, join(destination, filename))));
