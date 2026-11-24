// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { apiPath } from './api';
import { DEFAULT_PYTHON_API_URL, pythonApiUrl } from './env';

describe('pythonApiUrl', () => {
	it('defaults to the local API when unset or empty', () => {
		expect(pythonApiUrl(undefined)).toBe(DEFAULT_PYTHON_API_URL);
		expect(pythonApiUrl('')).toBe(DEFAULT_PYTHON_API_URL);
	});

	it('drops a trailing slash and rejects a value that is not a URL', () => {
		expect(pythonApiUrl('http://backend:3001/')).toBe('http://backend:3001');
		expect(() => pythonApiUrl('not a url')).toThrow(/PYTHON_API_URL/);
	});
});

describe('apiPath', () => {
	it('leaves paths as the backend serves them today, without a version segment', () => {
		expect(apiPath('/tags')).toBe('tags');
		expect(apiPath('tags/1')).toBe('tags/1');
	});
});
