// Class folders, Library and the browser assistant all open the same reviewed report.
export function growthReportHref(classId, {reportId, taskId, importId} = {}) {
  const params = new URLSearchParams();
  if (classId) params.set('class', classId);
  if (reportId) params.set('report', reportId);
  else if (taskId) params.set('task', taskId);
  else if (importId) params.set('import', importId);
  return '/dashboard/growth-reports' + (params.size ? '?' + params : '');
}

export function growthReportName(report) {
  const period = new Intl.DateTimeFormat('en-US', {month:'short', day:'numeric', year:'numeric', timeZone:'UTC'});
  return report.subject + ' Score Grid · ' + period.formatRange(new Date(report.date_from),new Date(report.date_to));
}

export function enabledReportFolders(config) {
  if (!config.browserAssistantEnabled) return [];
  return config.approvedProviders.filter(provider =>
    (provider === 'ixl' && config.approvedReportModes.ixl?.includes('growth')) ||
    (provider === 'quill' && config.approvedReportModes.quill?.includes('lessons')));
}

export function quillReportHref(classId, reportId) {
  const params = new URLSearchParams({tab:'reports',provider:'quill'});
  if (reportId) params.set('report', reportId);
  else params.set('import', '1');
  return '/classes/' + encodeURIComponent(classId) + '?' + params;
}

export function quillReportName(fact) {
  const period = new Intl.DateTimeFormat('en-US', {month:'short', day:'numeric', year:'numeric', timeZone:'UTC'});
  const method = fact.method === 'csv' ? 'Quill export' : 'Quill class totals';
  return method + ' · ' + fact.skill + ' · ' + period.formatRange(new Date(fact.dateFrom), new Date(fact.dateTo));
}
