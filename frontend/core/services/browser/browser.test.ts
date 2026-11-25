// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { afterEach, describe, expect, it, vi } from 'vitest';
import { adminBrowserService } from './admin';
import { answerUiBrowserService } from './answerUi';

afterEach(() => vi.unstubAllGlobals());

describe('browser services', () => {
	it('keeps the response, status, and abort signal for streamed answers', async () => {
		const response = new Response('answer stream', { status: 202 });
		const fetchMock = vi.fn().mockResolvedValue(response);
		vi.stubGlobal('fetch', fetchMock);
		const { signal } = new AbortController();

		const actual = await answerUiBrowserService.streamOpenUi({ message: 'test' }, signal);

		expect(actual).toBe(response);
		expect(actual.status).toBe(202);
		expect(await actual.text()).toBe('answer stream');
		expect(fetchMock).toHaveBeenCalledWith('/api/openui/stream', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: '{"message":"test"}',
			signal,
		});
	});

	it('passes multipart uploads through and preserves backend refusals', async () => {
		const response = new Response('{"detail":"Image required"}', { status: 422 });
		const fetchMock = vi.fn().mockResolvedValue(response);
		vi.stubGlobal('fetch', fetchMock);
		const form = new FormData();
		form.append('file', new Blob(['image']), 'logo.png');

		const actual = await adminBrowserService.extractBrand(form);

		expect(fetchMock).toHaveBeenCalledWith('/api/packs/admin/brand/extract', {
			method: 'POST',
			body: form,
		});
		expect(actual.status).toBe(422);
		await expect(actual.json()).resolves.toEqual({ detail: 'Image required' });
	});
});
