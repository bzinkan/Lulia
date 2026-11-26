'use client';

import { useEffect, useRef, useState } from 'react';
import { connectBrowserBridge } from '@/lib/browserBridge.mjs';

export function useLuliaForChrome(extensionIds, onReading, classId, teacherId) {
  const [ready, setReady] = useState(false);
  const receive = useRef(onReading);
  receive.current = onReading;
  const key = extensionIds.join(',');
  useEffect(() => {
    setReady(false);
    const bridge = connectBrowserBridge({extensionIds:key.split(','), teacherId, classId,
      onReady:setReady, onReading:raw => receive.current(raw)});
    return () => bridge.close();
  }, [key, teacherId, classId]);
  return ready;
}
