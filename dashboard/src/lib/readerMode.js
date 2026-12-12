'use client';

import { apiFetch } from './api';

export function fetchReaderMode() {
  return apiFetch('/api/v1/config')
    .then(({ reader_score_table_mode: mode }) => ['pilot', 'public'].includes(mode) ? mode : 'off')
    .catch(() => 'off');
}
