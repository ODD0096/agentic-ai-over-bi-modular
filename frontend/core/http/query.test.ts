// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { buildUrl, toQueryString } from './query';

describe('toQueryString', () => {
	it('leaves out missing values and writes numbers and booleans as text', () => {
		expect(toQueryString({ a: 1, b: false, c: undefined, d: null, e: 'x y', zero: 0 })).toBe(
			'a=1&b=false&e=x+y&zero=0',
		);
	});

	it('writes an array as one comma-separated value, as the previous client did', () => {
		expect(toQueryString({ ids: ['a', 'b', 'c'] })).toBe('ids=a%2Cb%2Cc');
	});

	it('is empty without params', () => {
		expect(toQueryString()).toBe('');
	});
});

describe('buildUrl', () => {
	it('joins base and path with one slash and appends the query', () => {
		expect(buildUrl('/api/', '/tags', { skip: 10 })).toBe('/api/tags?skip=10');
		expect(buildUrl('http://h:3001/api', 'tags')).toBe('http://h:3001/api/tags');
	});

	it('extends a query already in the path', () => {
		expect(buildUrl('/api', 'tags?x=1', { y: 2 })).toBe('/api/tags?x=1&y=2');
	});
});
