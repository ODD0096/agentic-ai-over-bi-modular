// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import path from 'node:path';
import { defineConfig } from 'vitest/config';

// The same aliases as tsconfig.json "paths". The specific ones come first: '@' alone would also match '@core/...'.
const root = import.meta.dirname;
const alias = [
	...['core', 'config', 'components', 'features', 'lib', 'hooks', 'test'].map((dir) => ({
		find: new RegExp(`^@${dir}/`),
		replacement: `${path.resolve(root, dir)}/`,
	})),
	{ find: /^@\//, replacement: `${root}/` },
];

export default defineConfig({
	test: {
		projects: [
			{
				resolve: { alias },
				test: {
					name: 'node',
					environment: 'node',
					include: ['**/*.test.ts'],
					exclude: ['node_modules/**', '.next/**'],
				},
			},
			{
				resolve: { alias },
				test: {
					name: 'dom',
					environment: 'jsdom',
					include: ['**/*.test.tsx'],
					exclude: ['node_modules/**', '.next/**'],
					setupFiles: ['./test/setup.ts'],
					css: { modules: { classNameStrategy: 'non-scoped' } },
				},
			},
		],
	},
});
