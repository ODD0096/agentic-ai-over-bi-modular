// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { afterEach, describe, expect, it, vi } from 'vitest';
import { pageQuery, requests } from './requests';

const json = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json' },
	});

const stubFetch = (respond: () => Response) => {
	const fetch = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () =>
		respond(),
	);
	vi.stubGlobal('fetch', fetch);
	return fetch;
};

afterEach(() => vi.unstubAllGlobals());

// The shim keeps the old call shape: a caller branches on `res.error`, nothing throws.
describe('requests (compatibility wrapper)', () => {
	it('resolves with the body on success and with an empty string for an answer without one', async () => {
		stubFetch(() => json({ data: [1], count: 1 }));
		expect(await requests.get('tags')).toEqual({ data: [1], count: 1 });
		stubFetch(() => new Response(null, { status: 204 }));
		expect(await requests.delete('tags/1')).toBe('');
	});

	it('resolves with { error: true, message } instead of throwing', async () => {
		stubFetch(() => json({ detail: 'Tag name taken' }, 409));
		expect(await requests.post('tags', {})).toEqual({ error: true, message: 'Tag name taken' });
		stubFetch(() => json({ error: 'Not yours' }, 403));
		expect(await requests.get('tags')).toEqual({ error: true, message: 'Not yours' });
	});

	it('uses a plain sentence for a failure with no message and for a lost connection', async () => {
		stubFetch(() => new Response('oops', { status: 500 }));
		expect(await requests.get('tags')).toMatchObject({
			error: true,
			message: expect.stringMatching(/not answering/i),
		});
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
		);
		expect(await requests.get('tags')).toMatchObject({
			error: true,
			message: expect.stringMatching(/not answering/i),
		});
	});

	it('sends query params, a JSON body, and a form without a content type', async () => {
		const fetch = stubFetch(() => json({}));
		await requests.get('tags', { ids: ['a', 'b'], skip: 0 });
		expect(String(fetch.mock.calls[0][0])).toMatch(/\/api\/tags\?ids=a%2Cb&skip=0$/);

		await requests.patch('tags/1', { name: 'n' });
		expect(fetch.mock.calls[1][1].method).toBe('PATCH');
		expect(fetch.mock.calls[1][1].body).toBe('{"name":"n"}');

		const form = new FormData();
		await requests.postForm('upload', form, { kind: 'csv' });
		expect(fetch.mock.calls[2][1].body).toBe(form);
		expect(new Headers(fetch.mock.calls[2][1].headers).has('Content-Type')).toBe(false);
	});

	it('returns a blob for postBlob and reads the JSON message of a failed one', async () => {
		stubFetch(() => new Response('yaml: 1', { status: 200 }));
		const ok = await requests.postBlob('export', {});
		expect((ok as { blob: Blob }).blob).toBeInstanceOf(Blob);
		stubFetch(() => json({ detail: 'Nothing to export' }, 400));
		expect(await requests.postBlob('export', {})).toEqual({
			error: true,
			message: 'Nothing to export',
		});
	});

	it('passes the abort signal through, and an aborted call resolves as an error', async () => {
		const controller = new AbortController();
		controller.abort();
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => Promise.reject(new DOMException('aborted', 'AbortError'))),
		);
		expect(await requests.get('tags', {}, controller)).toMatchObject({ error: true });
	});
});

describe('pageQuery', () => {
	it('leaves out what says nothing', () => {
		expect(pageQuery()).toEqual({});
		expect(pageQuery({ skip: 0, limit: 25 })).toEqual({ limit: 25 });
		expect(pageQuery({ skip: 50 })).toEqual({ skip: 50 });
	});
});
