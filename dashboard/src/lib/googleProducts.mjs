import { allowedGoogleUrl } from './integrationHandoff.mjs';
import { googleFileName } from './gradebook.mjs';

// Only explicit Google destinations get a logo. A PPTX download can contain student slides too.
const products = {
  doc: 'docs', docs: 'docs',
  form: 'forms', forms: 'forms', google_form: 'forms',
  sheet: 'sheets', sheets: 'sheets',
  slides: 'slides', student_slides: 'slides', google_slides: 'slides',
  classroom: 'classroom', drive: 'drive', google: 'google',
};

export function googleIconPath(kind) {
  if (!Object.hasOwn(products, kind)) return null;
  const product = products[kind];
  return product === 'google' ? '/icons/google.svg' : `/icons/google-${product}.svg`;
}

// Match a file's icon to its actual editor, ignoring query parameters and redirects.
export function googleProductForUrl(value) {
  const safe = allowedGoogleUrl(value);
  if (!safe) return null;
  const { hostname, pathname } = new URL(safe);
  if (hostname === 'classroom.google.com') return 'classroom';
  if (hostname === 'drive.google.com') return 'drive';
  return products[googleFileName(pathname)] || 'google';
}
