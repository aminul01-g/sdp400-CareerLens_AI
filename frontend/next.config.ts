import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";

// The browser calls the FastAPI service directly, so the CSP must name its
// origin. `NEXT_PUBLIC_API_URL` is inlined at build time, which is also when
// Next evaluates `headers()`; rebuild after changing the API origin.
const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
let apiOrigin: string;
try {
  apiOrigin = new URL(apiUrl).origin;
} catch {
  throw new Error(`NEXT_PUBLIC_API_URL is not a valid URL: ${apiUrl}`);
}

/**
 * Content Security Policy.
 *
 * This is the non-nonce form from the Next.js CSP guide: every app route is
 * statically rendered (the public pages in particular), and a nonce only works
 * on dynamically rendered pages. `'unsafe-inline'` is therefore required for
 * Next's hydration scripts and inline styles, so this policy limits where
 * resources can load from but is not a defence against injected inline script.
 * Moving to a nonce policy means forcing dynamic rendering for every route.
 *
 * `connect-src` names the API origin rather than a wildcard. Logos on job
 * postings are administrator-supplied URLs, so images allow `https:`; cleartext
 * images are permitted only during development.
 */
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data: blob: https:${isDev ? " http:" : ""}`,
  "font-src 'self' data:",
  `connect-src 'self' ${apiOrigin}${isDev ? " ws: wss:" : ""}`,
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: contentSecurityPolicy },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), interest-cohort=()",
  },
  ...(isDev
    ? []
    : [{ key: "Strict-Transport-Security", value: "max-age=31536000" }]),
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // The API is a separate FastAPI service, so there is no need to rewrite asset
  // URLs or add image domains for local images stored under /public.
  images: { unoptimized: true },
  // Type errors and lint errors both fail the build: a green build is a gate,
  // not a suggestion.
  typescript: { ignoreBuildErrors: false },
  async headers() {
    return [{ source: "/(.*)", headers: securityHeaders }];
  },
};

export default nextConfig;
