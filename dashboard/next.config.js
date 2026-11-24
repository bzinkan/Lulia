/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  async headers() {
    return [{
      source: '/report-ocr/worker.min.js',
      headers: [{
        key: 'Content-Security-Policy',
        value: "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'",
      }],
    }];
  },
};

module.exports = nextConfig;
