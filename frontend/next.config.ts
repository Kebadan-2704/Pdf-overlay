import type { NextConfig } from "next";

function extractOrigin(rawUrl: string | undefined): string {
  const trimmed = rawUrl?.trim();
  if (!trimmed) return "";
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.origin;
    }
  } catch {
    // Relative path such as /api/v1 has no external origin.
  }
  return "";
}

const publicApiOrigin = extractOrigin(process.env.NEXT_PUBLIC_API_URL);
const backendInternalOrigin = extractOrigin(process.env.BACKEND_INTERNAL_URL);

const backendInternalUrl = (
  process.env.BACKEND_INTERNAL_URL?.trim() ||
  publicApiOrigin ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const extraAllowedOrigins = Array.from(
  new Set(
    [
      "http://127.0.0.1:8000",
      "http://localhost:8000",
      publicApiOrigin,
      backendInternalOrigin,
    ].filter(Boolean)
  )
);

const isDesktopExport = process.env.NEXT_PUBLIC_DESKTOP_EXPORT === "1";

const contentSecurityPolicy = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'",
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data: blob:${publicApiOrigin ? ` ${publicApiOrigin}` : ""}`,
  "font-src 'self' data:",
  "worker-src 'self' blob:",
  `connect-src 'self' ${extraAllowedOrigins.join(" ")}`,
  "frame-ancestors 'none'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: isDesktopExport ? "export" : process.env.VERCEL ? undefined : "standalone",
  poweredByHeader: false,
  images: {
    unoptimized: true,
  },
  webpack: (config) => {
    config.resolve.alias.canvas = false;
    return config;
  },
  ...(!isDesktopExport
    ? {
        async rewrites() {
          return [
            {
              source: "/api/v1/:path*",
              destination: `${backendInternalUrl}/api/v1/:path*`,
            },
          ];
        },
        async headers() {
          return [
            {
              source: "/:path*",
              headers: [
                { key: "X-Content-Type-Options", value: "nosniff" },
                { key: "X-Frame-Options", value: "DENY" },
                { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
                {
                  key: "Permissions-Policy",
                  value: "camera=(), microphone=(), geolocation=()",
                },
                { key: "Content-Security-Policy", value: contentSecurityPolicy },
              ],
            },
          ];
        },
      }
    : {}),
};

export default nextConfig;
