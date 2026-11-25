// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { defineConfig, globalIgnores } from 'eslint/config';
import nextVitals from 'eslint-config-next/core-web-vitals';
import nextTs from 'eslint-config-next/typescript';

const HTTP_METHODS = 'GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS';

// Enforce that every API route handler is wrapped in an auth decorator
// (`withPublic` or `withPermission` from `@/auth/with-auth`) — never a bare
// handler. This makes "public vs permission-checked" an auditable, build-time
// guarantee: a new route that forgets a guard fails `next build` / `next lint`.
// Excludes app/api/auth/** (Better Auth's own `toNextJsHandler` export).
const routeAuthCoverage = {
	files: ['app/api/**/route.ts'],
	ignores: ['app/api/auth/**'],
	rules: {
		'no-restricted-syntax': [
			'error',
			{
				selector: `ExportNamedDeclaration > FunctionDeclaration[id.name=/^(${HTTP_METHODS})$/]`,
				message:
					'API route handlers must be wrapped: `export const GET = withPublic(fn)` or `withPermission({...})(fn)`, not a bare `export async function GET`.',
			},
			{
				selector: `ExportNamedDeclaration > VariableDeclaration > VariableDeclarator[id.name=/^(${HTTP_METHODS})$/]:not([init.callee.name='withPublic']):not([init.callee.callee.name='withPermission'])`,
				message:
					'API route handlers must be wrapped in withPublic(...) or withPermission({...})(...) from @/auth/with-auth.',
			},
		],
	},
};

// Imports use the layer aliases from tsconfig.json (@core, @config, @components, @features, @lib, @hooks, @test, and @/ for
// everything else), never a `../` climb: an alias says which layer a file reaches into, a relative path hides it and breaks
// when a file moves. Sibling imports (`./x`) stay, and stylesheets and SVGs keep their relative path.
const aliasImports = {
	files: ['**/*.{ts,tsx,mts}'],
	rules: {
		'no-restricted-imports': [
			'error',
			{
				patterns: [
					{
						// any '../' import except a stylesheet or an SVG
						regex: '^\\.\\./(?!.*\\.(css|svg)$)',
						message:
							'Use an alias import (@core, @config, @components, @features, @lib, @hooks, @test or @/) instead of a parent-relative path.',
					},
				],
			},
		],
	},
};

const frontendServiceBoundary = {
	files: [
		'app/**/*.{ts,tsx}',
		'components/**/*.{ts,tsx}',
		'features/**/*.{ts,tsx}',
		'common/**/*.{ts,tsx}',
		'hooks/**/*.{ts,tsx}',
		'contexts/**/*.{ts,tsx}',
		'lib/**/*.{ts,tsx}',
	],
	ignores: [
		'app/**/route.ts',
		'app/api/**',
		'lib/backendFetch.ts',
		'lib/work/relay.ts',
		'**/*.test.{ts,tsx}',
	],
	rules: {
		'no-restricted-globals': [
			'error',
			{
				name: 'fetch',
				message: 'Call a service in core/services to read or write backend data.',
			},
		],
		'no-restricted-syntax': [
			'error',
			{
				selector:
					"MemberExpression[object.name=/^(globalThis|window|self)$/][property.name='fetch']",
				message: 'Call a service in core/services to read or write backend data.',
			},
			{
				selector: "ImportSpecifier[imported.name='sendHttpRequest']",
				message: 'The HTTP transport belongs in services and server relays.',
			},
		],
	},
};

const eslintConfig = defineConfig([
	...nextVitals,
	...nextTs,
	routeAuthCoverage,
	aliasImports,
	frontendServiceBoundary,
	globalIgnores(['.next/**', 'out/**', 'build/**', 'next-env.d.ts', '.cache/**']),
]);

export default eslintConfig;
