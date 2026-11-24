// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import path from 'node:path';
import { defineConfig } from 'vitest/config';

const alias = { '@': path.resolve(import.meta.dirname) };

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
