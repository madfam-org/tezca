// Selva Atrium iframe allowance — see apps/web/next.config.ts for the full rationale.
// Tezca admin is internal-only (Janua SSO gated), surfacing it inside the Atrium does
// not relax any third-party trust boundary.
const SELVA_FRAME_ANCESTORS =
    "frame-ancestors 'self' https://selva.town https://*.selva.town https://*.madfam.io";

/** @type {import('next').NextConfig} */
const nextConfig = {
    output: "standalone",
    transpilePackages: ['@tezca/ui', '@tezca/lib', '@janua/nextjs', '@janua/ui', '@janua/typescript-sdk'],
    async headers() {
        return [
            {
                source: '/:path*',
                headers: [
                    { key: 'X-Frame-Options', value: 'SAMEORIGIN' },
                    { key: 'Content-Security-Policy', value: SELVA_FRAME_ANCESTORS },
                    // Keeps the console out of search engines. This rule is the one place
                    // that covers every response: pages, the middleware's redirect to
                    // /sign-in, API answers, static files and 404s. It needs no Host
                    // condition because this image serves only admin.tezca.mx
                    // (pinned by tests/test_web_runtime_manifests.py). app/robots.txt must
                    // leave `User-agent: *` open, or crawlers never read this header.
                    { key: 'X-Robots-Tag', value: 'noindex, nofollow' },
                ],
            },
        ];
    },
};

export default nextConfig;
