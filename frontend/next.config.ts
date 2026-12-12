import type { NextConfig } from "next";

// next.config is read at `next build` and baked into the standalone server: API_URL is a build arg (docker compose).
const apiUrl = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  output: "standalone",
  // POST /api/ask waits for the local LLM: model load (~35 s) + answer (+ one guard retry). The rewrite proxy's
  // default timeout is 30 s.
  experimental: { proxyTimeout: 300_000 },
  // Browser calls same-origin /api/*; the Next server forwards to the FastAPI container.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
