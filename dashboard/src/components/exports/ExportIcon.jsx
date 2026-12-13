import GoogleIcon from '@/components/GoogleIcon';
import { officeIconPath } from '@/lib/officeProducts.mjs';

export default function ExportIcon({ product, size = 18, onColor = false, fallback = null }) {
  const src = officeIconPath(product);
  if (!src) return <GoogleIcon product={product} size={size} onColor={onColor} fallback={fallback} />;

  // Office SVGs already include padding. Fill the same slot as the Google icons.
  const side = size + 4;
  return (
    <img src={src} alt="" aria-hidden="true" width={side} height={side}
      className={onColor ? 'inline-block shrink-0 align-middle rounded bg-white' : 'inline-block shrink-0 align-middle -m-0.5'} />
  );
}
