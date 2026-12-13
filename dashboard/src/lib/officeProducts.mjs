// Match the download key, not the source material: student_slides saves to Google.
const officeProducts = {
  docx: 'word',
  xlsx: 'excel',
  pptx: 'powerpoint',
  'pptx-edit': 'powerpoint',
  'pptx-look': 'powerpoint',
  'student-slides-pptx': 'powerpoint',
};

// Original artwork from https://www.office.com/
// https://res.cdn.office.net/officehub/images/content/images/unauth-odc/word-icon-a0719c261c.svg
// https://res.cdn.office.net/officehub/images/content/images/unauth-odc/excel-icon-058c14383a.svg
// https://res.cdn.office.net/officehub/images/content/images/unauth-odc/powerpoint-icon-1c34216af9.svg
export function officeIconPath(kind) {
  if (!Object.hasOwn(officeProducts, kind)) return null;
  return `/icons/microsoft-${officeProducts[kind]}.svg`;
}
