'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from './api';
import { useAuth } from '@/components/AuthContext';

const EXTENSION_ID = /^[a-p]{32}$/;
const disabled = { approvedProviders: [], approvedReportModes: {}, extensionIds: [], browserAssistantEnabled: false };

function extensionIds(list) {
  return Array.isArray(list) ? [...new Set(list.filter((id) => typeof id === 'string' && EXTENSION_ID.test(id)))] : [];
}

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
          extensionIds: extensionIds(response.report_share_extension_ids),
          browserAssistantEnabled: response.browser_assistant_enabled === true,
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
  };
}
