import { googleIconPath } from '@/lib/googleProducts.mjs';

// These local assets keep product colors independent of theme and button text.
// Workspace: https://www.gstatic.com/images/branding/productlogos/{docs,drive,forms,sheets,slides}_2026/v2/web/192px.svg
// Classroom: https://www.gstatic.com/classroom/logo_square_48.svg
// The four-color G is Lulia's existing Google sign-in artwork.
export default function GoogleIcon({ product, size = 18, onColor = false, fallback = null }) {
  const src = googleIconPath(product);
  if (!src) return fallback;
  return (
    <img src={src} alt="" aria-hidden="true" width={size} height={size}
      className={onColor ? 'inline-block shrink-0 align-middle box-content rounded bg-white p-0.5' : 'inline-block shrink-0 align-middle'} />
  );
}
