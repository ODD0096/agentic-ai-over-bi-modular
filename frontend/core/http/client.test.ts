// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it, vi } from 'vitest';
import { createHttpClient } from './client';
import { isApiError, type ApiError } from './errors';
import { BACKEND_RETRY } from './retry';
import type { Interceptor } from './types';

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
	new Response(JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json', ...headers },
	});

const failure = (call: Promise<unknown>) =>
	call.then(
		() => {
			throw new Error('expected a failure');
		},
		(e) => e as ApiError,
	);

const setup = (respond: (url: string, init: RequestInit) => Response | Promise<Response>) => {
	const fetch = vi.fn(async (url: string, init: RequestInit) => respond(url, init));
	return { fetch, client: createHttpClient({ baseUrl: '/api', fetch }) };
};

describe('createHttpClient', () => {
	it('joins the base and the path whether or not the path starts with a slash', async () => {
		const { client, fetch } = setup(() => json({}));
		await client.get('tags');
		await client.get('/zones');
		expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/api/tags', '/api/zones']);
	});

	it('sends a plain body as JSON with a content type, and leaves FormData alone', async () => {
		const { client, fetch } = setup(() => json({ ok: true }));
		await client.post('tags', { name: 'a' });
		const form = new FormData();
		form.append('file', 'x');
		await client.post('upload', form);

		const [, jsonInit] = fetch.mock.calls[0];
		expect(jsonInit.body).toBe('{"name":"a"}');
		expect(new Headers(jsonInit.headers).get('Content-Type')).toBe('application/json');
		const [, formInit] = fetch.mock.calls[1];
		expect(formInit.body).toBe(form);
		expect(new Headers(formInit.headers).has('Content-Type')).toBe(false);
	});

	it('does not send a body on GET', async () => {
		const { client, fetch } = setup(() => json({}));
		await client.request('GET', 'tags', { body: { ignored: true } });
		expect(fetch.mock.calls[0][1].body).toBeUndefined();
	});

	it('reads JSON, text and blob answers, and nothing for an empty answer', async () => {
		const { client } = setup((url) =>
			url.endsWith('/empty') ? new Response(null, { status: 204 }) : json({ a: 1 }),
		);
		expect(await client.get('x')).toEqual({ a: 1 });
		expect(await client.get('empty')).toBeUndefined();
		expect(await client.get<string>('x', { responseType: 'text' })).toBe('{"a":1}');
		expect(await client.get<Blob>('x', { responseType: 'blob' })).toBeInstanceOf(Blob);
	});

	it('throws an ApiError carrying the server message: FastAPI detail, then the route handler error', async () => {
		const detail = setup(() => json({ detail: 'Tag name taken' }, 409));
		const error = setup(() => json({ error: 'Not allowed here' }, 400));
		await expect(detail.client.post('tags', {})).rejects.toMatchObject({
			status: 409,
			message: 'Tag name taken',
			code: 'http',
		});
		await expect(error.client.get('x')).rejects.toMatchObject({ message: 'Not allowed here' });
	});

	it('falls back to a plain sentence when the answer has no message', async () => {
		const { client } = setup(() => new Response('<html>boom</html>', { status: 500 }));
		const error = await failure(client.get('x'));
		expect(isApiError(error)).toBe(true);
		expect(error.message).toMatch(/not answering/i);
		expect(error.details).toBe('<html>boom</html>');
	});

	it('maps statuses to codes', async () => {
		const codes = await Promise.all(
			[401, 403, 404, 503, 418].map(async (status) => {
				const { client } = setup(() => json({}, status));
				return (await failure(client.get('x'))).code;
			}),
		);
		expect(codes).toEqual(['unauthorized', 'forbidden', 'not_found', 'unavailable', 'http']);
	});

	it('reports a lost connection as a network error and an abort as aborted', async () => {
		const down = setup(() => {
			throw new TypeError('Failed to fetch');
		});
		await expect(down.client.get('x')).rejects.toMatchObject({ code: 'network', status: 0 });

		const controller = new AbortController();
		controller.abort();
		const aborted = setup(() => {
			throw new DOMException('aborted', 'AbortError');
		});
		await expect(aborted.client.get('x', { signal: controller.signal })).rejects.toMatchObject({
			code: 'aborted',
		});
	});

	it('runs request interceptors in order and tells error interceptors about a failure', async () => {
		const seen: string[] = [];
		const first: Interceptor = {
			request: (r) => (r.headers.set('x-a', '1'), r),
		};
		const second: Interceptor = {
			request: (r) => (seen.push(r.headers.get('x-a') ?? 'missing'), r),
			error: (e) => void seen.push(`error ${e.status}`),
		};
		const fetch = vi.fn(async () => json({}, 500));
		const client = createHttpClient({ baseUrl: '/api', fetch, interceptors: [first, second] });
		await client.get('x').catch(() => undefined);
		expect(seen).toEqual(['1', 'error 500']);
	});

	it('retries a read after a gateway answer but never a write', async () => {
		vi.useFakeTimers();
		try {
			let calls = 0;
			const fetch = vi.fn(async () => (++calls < 3 ? json({}, 503) : json({ ok: true })));
			const client = createHttpClient({ baseUrl: '/api', fetch, retry: BACKEND_RETRY });
			const read = client.get('x');
			await vi.runAllTimersAsync();
			expect(await read).toEqual({ ok: true });
			expect(fetch).toHaveBeenCalledTimes(3);

			fetch.mockClear();
			calls = 0;
			const write = failure(client.post('x', {}));
			await vi.runAllTimersAsync();
			expect((await write).status).toBe(503);
			expect(fetch).toHaveBeenCalledTimes(1);
		} finally {
			vi.useRealTimers();
		}
	});

	it('hands back the checked response for streaming', async () => {
		const { client } = setup(() => new Response('data: hi\n\n'));
		const response = await client.stream('chat', { method: 'POST', body: { q: 1 } });
		expect(await response.text()).toBe('data: hi\n\n');
	});
});
