// CloudFront viewer-request function for files.lulialessonlab.com.
// The buckets stay private. Only the folders the app links to publicly are served:
// never answer keys and class sets (assignments/, coded/) or anything in the scans bucket.
function handler(event) {
    var request = event.request;
    var allowed = /^\/(lulia-activities\/activities\/|lulia-uploads\/images\/|lulia-generated\/(decks|hotspots|images|library|plans|uploads|videos|worksheets)\/)[^?#]+$/;

    if (!allowed.test(request.uri) || request.uri.indexOf('..') !== -1) {
        return { statusCode: 403, statusDescription: 'Forbidden' };
    }

    // Links are /<bucket>/<key>. Each bucket is its own origin, so the origin sees /<key>.
    request.uri = request.uri.replace(/^\/[^\/]+/, '');
    return request;
}
