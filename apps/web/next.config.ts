import fs from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

// Allow monorepo root .env NEXT_PUBLIC_* / BACKEND_URL vars to work when apps/web/.env.local is absent.
function loadMonorepoPublicEnv(): void {
  const candidates = [
    path.resolve(process.cwd(), "../../.env"),
    path.resolve(process.cwd(), "../.env"),
  ];
  for (const envPath of candidates) {
    if (!fs.existsSync(envPath)) continue;
    const raw = fs.readFileSync(envPath, "utf-8");
    for (const line of raw.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) continue;
      const eqIdx = trimmed.indexOf("=");
      if (eqIdx <= 0) continue;
      const key = trimmed.slice(0, eqIdx).trim();
      if (
        !key.startsWith("NEXT_PUBLIC_") &&
        key !== "BACKEND_URL" &&
        key !== "ECHO_INTERNAL_BACKEND_URL"
      ) {
        continue;
      }
      if (process.env[key]) continue;
      let val = trimmed.slice(eqIdx + 1).trim();
      if (
        (val.startsWith('"') && val.endsWith('"')) ||
        (val.startsWith("'") && val.endsWith("'"))
      ) {
        val = val.slice(1, -1);
      }
      if (val) {
        process.env[key] = val;
      }
    }
    break;
  }
}

loadMonorepoPublicEnv();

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
