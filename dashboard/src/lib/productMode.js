'use client';
// Product-mode helper. The backend (GET /api/v1/config) is the source of truth so
// the mode can be flipped via backend env with NO frontend rebuild. Default
// 'planning' so the focused product renders immediately (content surfaces only
// appear in 'full' mode after the config resolves). See backend config.feature_flags.
import { useEffect, useState } from 'react';
import { apiFetch } from './api';

export const DEFAULT_MODE = process.env.NEXT_PUBLIC_LULIA_MODE || 'planning';

let _modePromise = null;

export function fetchProductMode() {
  if (!_modePromise) {
    _modePromise = apiFetch('/api/v1/config')
      .then((cfg) => cfg?.product_mode || DEFAULT_MODE)
      .catch(() => DEFAULT_MODE);
  }
  return _modePromise;
}

export function useProductMode() {
  const [mode, setMode] = useState(DEFAULT_MODE);
  useEffect(() => {
    let on = true;
    fetchProductMode().then((m) => { if (on) setMode(m); });
    return () => { on = false; };
  }, []);
  return mode;
}

export function isFullProduct(mode) {
  return mode === 'full';
}
