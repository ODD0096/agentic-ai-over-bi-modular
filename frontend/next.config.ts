// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import path from 'node:path';
import dotenv from 'dotenv';
import type { NextConfig } from 'next';
import createNextIntlPlugin from 'next-intl/plugin';

dotenv.config({ path: path.resolve(__dirname, '..', '.env') });

// No telemetry from the OpenUI packages or from Next (as in Frontier's web app).
process.env.OPENUI_TELEMETRY_DISABLED = '1';
process.env.DO_NOT_TRACK = '1';
process.env.NEXT_TELEMETRY_DISABLED = '1';

// NOTE: there are intentionally no `rewrites()`. Every /api/* path that used to
// be proxied to the Python backend via a rewrite is now served by a dedicated,
// permission-gated route handler under app/api/** that forwards to the backend
// (see auth/proxy-backend.ts + withPermission). Rewrites bypass route handlers,
// so they can't be access-controlled — hence the move.
// Security headers (review of 11 Nov 2026, S9; roadmap spec 0.2). The ones that are the same on every path live
// here; the content security policy needs a fresh nonce per request and the frame and HSTS headers depend on the
// path and host, so proxy.ts sets those.
const SECURITY_HEADERS = [
	{ key: 'X-Content-Type-Options', value: 'nosniff' },
	{ key: 'Referrer-Policy', value: 'same-origin' },
];

const nextConfig: NextConfig = {
	output: process.env.NEXT_OUTPUT === 'standalone' ? 'standalone' : undefined,
	async headers() {
		return [{ source: '/:path*', headers: SECURITY_HEADERS }];
	},
	outputFileTracingRoot: path.resolve(__dirname, '..'),
	transpilePackages: ['@nvidia/foundations-react-core'],
	turbopack: {
		// react-lang mounts the OpenUI devtools in development, fetched from a CDN: use an empty module.
		resolveAlias: { '@openuidev/devtools': './lib/openui/no-devtools.ts' },
		rules: {
			'*.svg': {
				loaders: [{ loader: '@svgr/webpack', options: { svgo: false } }],
				as: '*.js',
			},
		},
	},
};

// Translations: the catalogue loader and the language (a cookie, no locale in the URL) live in core/i18n/request.ts.
const withNextIntl = createNextIntlPlugin('./core/i18n/request.ts');

export default withNextIntl(nextConfig);
