// Percentages refer to the fixed page in the generated HTML, not a physical printer.
export function fitPercent(viewport, paper) {
  return viewport > 0 && paper > viewport
    ? Math.max(1, Math.floor(viewport / paper * 100)) : 100;
}

// Null tracks the available width on resize. Walking back down reaches Fit exactly.
const sizes = [25, 50, 75, 100, 125, 150, 175, 200];
export const maxZoom = sizes.at(-1);

// Keep the measured width selectable even when it falls between presets.
export function zoomOptions(fit) {
  return [fit, ...sizes.filter(size => size > fit)];
}

export function changeZoom(current, fit, action) {
  const shown = Math.max(fit, current ?? fit);
  if (action === 'fit' || action === fit) return null;
  if (typeof action === 'number') return action > fit && sizes.includes(action) ? action : current;
  if (action === 'in') return sizes.find(size => size > shown) ?? maxZoom;
  if (action === 'out') return sizes.findLast(size => size > fit && size < shown) ?? null;
  return current;
}

// These shortcuts only apply while focus is in this preview. Leave browser zoom
// and any editable response field inside the document to their normal handlers.
export function previewKey(event, { expanded = false, pageCount = 0 } = {}) {
  if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented || event.isComposing
      || event.target?.isContentEditable || event.target?.closest?.('input, select, textarea')) return null;
  if (expanded && event.key === 'Escape') return 'exit';
  if (expanded && pageCount > 1 && !event.shiftKey) {
    if (event.key === 'ArrowLeft') return 'previous';
    if (event.key === 'ArrowRight') return 'next';
  }
  switch (event.key) {
    case '+':
    case '=': return 'in';
    case '-': return 'out';
    case '0': return 'fit';
    default: return null;
  }
}

// Use the latest measured positions for both arrows and direct page jumps.
export function previewPageTop(starts, page) {
  if (!Number.isInteger(page) || page < 1 || page > starts.length) return null;
  return page === 1 ? 0 : starts[page - 1];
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

// Scroll only the sandboxed sheet. Each pane has its own layout and scroll
// position, especially when an adaptation drops or rearranges a question.
export function focusPreviewQuestion(frame, number, { align = false } = {}) {
  const doc = frame.contentDocument;
  if (!doc) return false;
  // The same sheet stays loaded as teachers step among editable questions.
  const previous = doc.querySelector('[data-lulia-question-focus]');
  if (previous) delete previous.dataset.luliaQuestionFocus;
  if (!number) return false;
  // Earlier saved worksheets print "4." in a question-number span.
  const markers = Array.from(doc.querySelectorAll('.question .qnum, .question .question-number'))
    .filter(el => el.textContent.trim().replace(/\.$/, '') === String(number));
  const question = markers.length === 1 && markers[0].closest('.question');
  if (!question) return false;
  question.dataset.luliaQuestionFocus = '';

  const { left, top, width, height } = question.getBoundingClientRect();
  const win = frame.contentWindow;
  const x = left + win.scrollX;
  const y = top + win.scrollY;
  const viewport = doc.documentElement.clientWidth;
  // An actual-size sheet can put the entire second column off screen. If
  // the question is wider than the pane, keep its number in view.
  const horizontal = x + width <= viewport ? 0 : x - Math.max(12, (viewport - width) / 2);
  // In a stacked mobile editor the top of the frame may be all that's
  // visible. Bring a newly chosen item up even when it fits inside the frame.
  const changed = previous && previous !== question;
  const keepHeading = !align && !changed && y + height + 16 <= frame.clientHeight;
  win.scrollTo(Math.max(0, horizontal), keepHeading ? 0 : Math.max(0, y - 24));
  return true;
}
