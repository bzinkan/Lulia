'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from './api';

const fetchReaderConfig = () => apiFetch('/api/v1/config').catch(() => ({}));

export async function fetchReaderMode() {
  const { reader_score_table_mode: mode } = await fetchReaderConfig();
  return ['pilot', 'public'].includes(mode) ? mode : 'off';
}

export function useReaderConfig() {
  const [config, setConfig] = useState(null);
  useEffect(() => {
    let active = true;
    fetchReaderConfig().then(value => { if (active) setConfig(value); });
    return () => { active = false; };
  }, []);
  return config;
}

export function canPromoteReader(config) {
  return config?.reader_score_table_mode === 'public';
}
