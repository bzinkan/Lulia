// Percentages refer to the fixed page in the generated HTML, not a physical printer.
export function fitPercent(viewport, paper) {
  return viewport > 0 && paper > viewport
    ? Math.max(1, Math.floor(viewport / paper * 100)) : 100;
}

// Null tracks the available width on resize. Walking back down reaches Fit exactly.
const sizes = [25, 50, 75, 100, 125, 150, 175, 200];
export const maxZoom = sizes.at(-1);

export function changeZoom(current, fit, action) {
  const shown = Math.max(fit, current ?? fit);
  if (action === 'fit') return null;
  if (action === 'in') return sizes.find(size => size > shown) ?? maxZoom;
  if (action === 'out') return sizes.findLast(size => size > fit && size < shown) ?? null;
  return current;
}

// These shortcuts only apply while focus is in this preview. Leave browser zoom
// and any editable response field inside the document to their normal handlers.
export function previewKey(event) {
  if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented || event.isComposing
      || event.target?.isContentEditable || event.target?.closest?.('input, select, textarea')) return null;
  switch (event.key) {
    case '+':
    case '=': return 'in';
    case '-': return 'out';
    case '0': return 'fit';
    default: return null;
  }
}

// Preview pages are the explicit sheet wrappers. A long flowing sheet may
// paginate differently on paper, so never infer page numbers from its height.
export function previewPage(starts, scrollTop, maxScroll, selected = 1) {
  if (!starts.length) return 0;
  // A short last sheet may fit alongside the preceding one at the scroll
  // limit. Preserve a deliberate jump to either of those visible sheets.
  if (scrollTop >= maxScroll - 1) {
    if (starts[selected - 1] >= maxScroll - 1) return selected;
    return maxScroll > 1 ? starts.length : 1;
  }
  return Math.max(1, starts.findLastIndex(top => top <= scrollTop + 1) + 1);
}
