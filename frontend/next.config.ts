import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // `/` -> `/ar`. Done here rather than in app/page.tsx because [locale]/layout.tsx is the root
  // layout (it sets <html lang dir>), and a page outside it would have no root layout.
  async redirects() {
    return [{ source: "/", destination: "/ar", permanent: false }];
  },
};

export default nextConfig;
