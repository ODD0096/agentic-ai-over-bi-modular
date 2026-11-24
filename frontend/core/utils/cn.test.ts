// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { cn } from './cn';

describe('cn', () => {
	it('joins class names and skips falsy values', () => {
		expect(cn('a', false && 'b', undefined, 'c')).toBe('a c');
	});

	it('lets the last conflicting Tailwind utility win', () => {
		expect(cn('p-2 text-sm', 'p-4')).toBe('text-sm p-4');
	});
});
