import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    agentFeedback: true,
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    // On Vercel, root vercel.json routes /api/* and /health directly to the FastAPI service.
    // Locally, Next.js proxies /api/* and /health to FastAPI so frontend & backend share one origin.
    if (process.env.VERCEL) {
      return [];
    }
    const backendOrigin =
      process.env.BACKEND_URL ||
      process.env.ECHO_INTERNAL_BACKEND_URL ||
      "http://127.0.0.1:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${backendOrigin}/api/:path*`,
      },
      {
        source: "/health",
        destination: `${backendOrigin}/health`,
      },
    ];
  },
};

export default nextConfig;
