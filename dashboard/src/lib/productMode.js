'use client';
// Product-mode helper. The backend (GET /api/v1/config) is the source of truth so
// the mode can be flipped via backend env with NO frontend rebuild. Default
// 'launch' so the focused curriculum-engine product renders immediately (extra
// surfaces only appear in 'full' mode after the config resolves). See backend
// config.feature_flags. Older env files may still say 'planning'; treat that as
// launch.
import { useEffect, useState } from 'react';
import { apiFetch } from './api';

export const DEFAULT_MODE = normalizeMode(process.env.NEXT_PUBLIC_LULIA_MODE || 'launch');

let _modePromise = null;

export function fetchProductMode() {
  if (!_modePromise) {
    _modePromise = apiFetch('/api/v1/config')
      .then((cfg) => normalizeMode(cfg?.product_mode || DEFAULT_MODE))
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
  return normalizeMode(mode) === 'full';
}

export function isLaunchProduct(mode) {
  return normalizeMode(mode) === 'launch';
}

function normalizeMode(mode) {
  return mode === 'planning' ? 'launch' : mode;
}
