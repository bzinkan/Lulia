// The dashboard owns the authenticated API session. The extension can invoke
// only these operations on the class paired with this port.
const routes = {
  optioncSource:['optionc/source',['command','assignmentId']],
  optioncNavigate:['optionc/navigate',['controls','links','objective']],
  optioncAuthorize:['optionc/authorize',['assignmentId','revision','destinationKey']],
  optioncReceipt:['optionc/receipt',['assignmentId','destinationKey','rows','outcome']],
  optioncHistory:['optionc/history',['assignmentId']],
  optioncStop:['optionc/stop',[]],
  dojoSource:['classdojo/source',['command','assignmentId']],
  dojoConfirm:['classdojo/confirm',['assignmentId','revision','studentIds']],
};

export function teacherSiteRequest(post,classId,message) {
  const route = Object.hasOwn(routes,message.action) && routes[message.action];
  if (!route || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(message.operationId))
    throw new Error('This classroom task is unavailable.');
  const body = Object.fromEntries(route[1].filter(k=>message.inputs?.[k] != null &&
    !(k==='assignmentId' && message.inputs[k]==='')).map(k=>[k,message.inputs[k]]));
  return post('/api/v1/lulia/browser-tasks/' + encodeURIComponent(classId) + '/teacher-sites/' + route[0],body,message.operationId);
}
