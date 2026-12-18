import { optioncClassLabel } from '../../dashboard/src/lib/optioncOverview.mjs';
import { recognizeScores } from './score-recognition.js';
import { readerActions } from '../../dashboard/src/lib/readerActions.mjs';
import { videoDiscovery } from './video-picker.js';
import { detectContext } from './detect-context.js';
import { readingSource } from './reading-source.js';
import { classroomPicker } from './classroom-picker.js';

// Chrome injects classic scripts. Assemble only local, reviewed functions and data at build time.
export function bundlePicker(assets) {
  return '(() => {\n' + [videoDiscovery, recognizeScores, optioncClassLabel, detectContext, readingSource, classroomPicker].join('\n')
    + '\nreturn classroomPicker(' + JSON.stringify(assets) + ',' + JSON.stringify(readerActions) + ');\n})();\n';
}
