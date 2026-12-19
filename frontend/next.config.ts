import type { NextConfig } from 'next'

const staticExport = process.env.GATE3_AMPLIFY_EXPORT === '1'
if (staticExport && ![
  process.env.NEXT_PUBLIC_GATE3_API,
  process.env.NEXT_PUBLIC_GATE3_COGNITO_DOMAIN,
  process.env.NEXT_PUBLIC_GATE3_COGNITO_CLIENT,
].every(Boolean)) {
  throw new Error('Set the Gate 3 API origin, Cognito domain and Cognito client for the Amplify export.')
}

const config: NextConfig = {
  poweredByHeader: false,
  devIndicators: false,
  allowedDevOrigins: process.env.CODEX_PREVIEW_HOST ? [process.env.CODEX_PREVIEW_HOST] : [],
  ...(staticExport ? {
    output: 'export',
  } : {
    async rewrites() {
      return [{ source: '/api/:path*', destination: `${process.env.GATE3_API_URL ?? 'http://127.0.0.1:8011'}/api/:path*` }]
    },
  }),
}

export default config
