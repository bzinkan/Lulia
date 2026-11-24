'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from './api';
import { useAuth } from '@/components/AuthContext';

const disabled = { approvedProviders: [], approvedReportModes: {}, approvedSurfaces: [], allowSynthetic: false };

export function useReportShareConfig() {
  const [config, setConfig] = useState(disabled);
  const { teacher } = useAuth();

  useEffect(() => {
    const controller = new AbortController();
    apiFetch('/api/v1/config', { signal: controller.signal }).then((response) => {
      if (!controller.signal.aborted) {
        setConfig({
          approvedProviders: response.report_share_providers ?? [],
          approvedReportModes: response.report_share_modes ?? {},
          approvedSurfaces: response.report_share_surfaces ?? [],
          allowSynthetic: response.report_share_synthetic === true,
        });
      }
    }).catch(() => {});
    return () => controller.abort();
  }, []);

  return { ...config, allowSynthetic: config.allowSynthetic || teacher?.report_share_synthetic === true };
}
