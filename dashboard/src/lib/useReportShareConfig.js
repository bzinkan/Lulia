'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from './api';
import { useAuth } from '@/components/AuthContext';
import { extensionIds } from '@/components/report-share/extensionReading.mjs';

const disabled = { approvedProviders: [], approvedReportModes: {}, approvedSurfaces: [], extensionIds: [], allowSynthetic: false, browserAssistantEnabled: false };

export function useReportShareConfig() {
  const [config, setConfig] = useState({...disabled, loading:true});
  const { teacher } = useAuth();

  useEffect(() => {
    const controller = new AbortController();
    apiFetch('/api/v1/config', { signal: controller.signal }).then((response) => {
      if (!controller.signal.aborted) {
        setConfig({
          loading:false,
          approvedProviders: response.report_share_providers ?? [],
          approvedReportModes: response.report_share_modes ?? {},
          approvedSurfaces: response.report_share_surfaces ?? [],
          extensionIds: extensionIds(response.report_share_extension_ids),
          browserAssistantEnabled: response.browser_assistant_enabled === true,
          allowSynthetic: response.report_share_synthetic === true,
        });
      }
    }).catch(() => { if (!controller.signal.aborted) setConfig({...disabled, loading:false}); });
    return () => controller.abort();
  }, []);

  const entitled = teacher?.browser_assistant_enabled === true;
  return {
    ...config,
    browserAssistantEnabled: entitled || config.browserAssistantEnabled,
    extensionIds: entitled ? extensionIds(teacher.browser_assistant_extension_ids) : config.extensionIds,
    allowSynthetic: config.allowSynthetic || teacher?.report_share_synthetic === true,
  };
}
