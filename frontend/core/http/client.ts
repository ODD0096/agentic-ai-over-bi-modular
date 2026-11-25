// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { abortedError, apiErrorFromResponse, networkError, type ApiError } from './errors';
import { buildUrl } from './query';
import { fetchWithRetry, NO_RETRY } from './retry';
import type {
	HttpMethod,
	HttpRequest,
	Interceptor,
	RequestOptions,
	ResponseType,
	RetryPolicy,
} from './types';

export type HttpClientConfig = {
	baseUrl: string;
	interceptors?: readonly Interceptor[];
	retry?: RetryPolicy;
	credentials?: RequestCredentials;
	/** Replaces the global `fetch`; for tests. */
	fetch?: (url: string, init: RequestInit) => Promise<Response>;
};

const isRawBody = (body: unknown): body is BodyInit =>
	typeof body === 'string' ||
	body instanceof FormData ||
	body instanceof Blob ||
	body instanceof URLSearchParams ||
	body instanceof ArrayBuffer ||
	ArrayBuffer.isView(body);

const readBody = async (res: Response): Promise<unknown> => {
	const text = await res.text().catch(() => '');
	if (!text) return undefined;
	try {
		return JSON.parse(text);
	} catch {
		return text;
	}
};

const parse = async <T>(res: Response, type: ResponseType): Promise<T> => {
	if (type === 'response') return res as T;
	if (type === 'blob') return (await res.blob()) as T;
	if (type === 'text') return (await res.text()) as T;
	return (await readBody(res)) as T;
};

/** Send a request whose caller needs the unconsumed body and original HTTP status. */
export const sendHttpRequest = (url: string, init?: RequestInit): Promise<Response> =>
	fetch(url, init);

export const createHttpClient = (config: HttpClientConfig) => {
	const interceptors = config.interceptors ?? [];
	const policy = config.retry ?? NO_RETRY;
	const doFetch = config.fetch ?? sendHttpRequest;

	const buildRequest = async (
		method: HttpMethod,
		path: string,
		options: RequestOptions,
	): Promise<HttpRequest> => {
		const headers = new Headers(options.headers);
		let body: BodyInit | null | undefined;
		if (options.body !== undefined && method !== 'GET' && method !== 'HEAD') {
			if (isRawBody(options.body)) {
				body = options.body;
			} else {
				body = JSON.stringify(options.body);
				if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
			}
		}
		let request: HttpRequest = {
			method,
			url: buildUrl(config.baseUrl, path, options.query),
			headers,
			body,
			signal: options.signal,
			cache: options.cache,
			next: options.next,
		};
		for (const interceptor of interceptors) {
			if (interceptor.request) request = await interceptor.request(request);
		}
		return request;
	};

	const fail = async (error: ApiError, request: HttpRequest): Promise<never> => {
		for (const interceptor of interceptors) await interceptor.error?.(error, request);
		throw error;
	};

	/** Send the request and return the answer, or throw an `ApiError` for anything that is not a success. */
	const send = async (
		method: HttpMethod,
		path: string,
		options: RequestOptions = {},
	): Promise<Response> => {
		const request = await buildRequest(method, path, options);
		const init: RequestInit & { next?: RequestOptions['next'] } = {
			method: request.method,
			headers: request.headers,
			body: request.body,
			signal: request.signal,
			cache: request.cache,
			credentials: config.credentials,
			next: request.next,
		};
		const res = await fetchWithRetry(doFetch, request.url, init, policy);
		if (!res) return fail(request.signal?.aborted ? abortedError() : networkError(), request);
		if (!res.ok) {
			const body = await readBody(res);
			return fail(
				apiErrorFromResponse(
					res.status,
					body,
					res.headers.get('x-request-id') ?? undefined,
				),
				request,
			);
		}
		return res;
	};

	const request = async <T>(
		method: HttpMethod,
		path: string,
		options: RequestOptions = {},
	): Promise<T> => parse<T>(await send(method, path, options), options.responseType ?? 'json');

	type Options = Omit<RequestOptions, 'body'>;
	return {
		request,
		get: <T>(path: string, options?: Options) => request<T>('GET', path, options),
		post: <T>(path: string, body?: unknown, options?: Options) =>
			request<T>('POST', path, { ...options, body }),
		put: <T>(path: string, body?: unknown, options?: Options) =>
			request<T>('PUT', path, { ...options, body }),
		patch: <T>(path: string, body?: unknown, options?: Options) =>
			request<T>('PATCH', path, { ...options, body }),
		delete: <T>(path: string, options?: Options) => request<T>('DELETE', path, options),
		/** The checked `Response`, for a caller that reads the body as a stream (chat, long answers). */
		stream: (path: string, options: RequestOptions & { method?: HttpMethod } = {}) =>
			send(options.method ?? 'GET', path, options),
	};
};

export type HttpClient = ReturnType<typeof createHttpClient>;
