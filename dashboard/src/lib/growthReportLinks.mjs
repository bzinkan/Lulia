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
