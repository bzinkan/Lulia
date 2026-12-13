'use client';

import { useLayoutEffect, useRef } from 'react';

// Wrapped toolbars can put the export button at either edge of the workspace.
// Keep the icon column and labels inside the page, including beside a docked assistant.
export default function ExportPopover({ className, ...props }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const panel = ref.current;
    const anchor = panel.parentElement;
    const workspace = panel.closest('main') || document.documentElement;

    function fit() {
      // In narrow Create panes the toolbar owns positioning via its container query.
      if (panel.offsetParent !== anchor) {
        panel.style.removeProperty('max-width');
        panel.style.removeProperty('right');
        return;
      }
      const bounds = workspace.getBoundingClientRect();
      const start = Math.max(0, bounds.left) + 8;
      const end = Math.min(document.documentElement.clientWidth, bounds.right) - 8;
      panel.style.maxWidth = `${Math.max(0, end - start)}px`;
      const buttonEnd = anchor.getBoundingClientRect().right;
      const panelEnd = Math.min(end, Math.max(start + panel.offsetWidth, buttonEnd));
      panel.style.right = `${buttonEnd - panelEnd}px`;
    }

    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(workspace);
    observer.observe(anchor);
    observer.observe(anchor.parentElement);
    window.addEventListener('resize', fit);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', fit);
    };
  }, []);

  return <div ref={ref} className={`absolute top-full ${className}`} {...props} />;
}
