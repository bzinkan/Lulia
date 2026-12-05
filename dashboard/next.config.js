/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  async redirects() {
    return [{ source: '/reteach', destination: '/grades', permanent: false }];
  },
};

module.exports = nextConfig;
