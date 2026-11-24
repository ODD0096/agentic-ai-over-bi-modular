// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { ApiError } from './errors';

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' | 'HEAD';

export type QueryValue = string | number | boolean | string[] | null | undefined;
export type QueryParams = Record<string, QueryValue>;

/** How the answer is read. `response` hands back the checked `Response` for a caller that streams it. */
export type ResponseType = 'json' | 'text' | 'blob' | 'response';

export type RequestOptions = {
	query?: QueryParams;
	/** A plain value is sent as JSON; `FormData`, `Blob`, `string` and `URLSearchParams` are sent as they are. */
	body?: unknown;
	signal?: AbortSignal | null;
	responseType?: ResponseType;
	/** Extra headers. Reserved for the interceptors and the stream/upload helpers, a service does not set headers. */
	headers?: Record<string, string>;
	cache?: RequestCache;
	/** Next.js data-cache hints for a request made from a server component. */
	next?: { tags?: string[]; revalidate?: number | false };
};

/** The request as the interceptors see it, before it is sent. */
export type HttpRequest = {
	method: HttpMethod;
	url: string;
	headers: Headers;
	body?: BodyInit | null;
	signal?: AbortSignal | null;
	cache?: RequestCache;
	next?: RequestOptions['next'];
};

export type Interceptor = {
	/** Change or replace the request before it is sent. Run in the order the interceptors are listed. */
	request?: (request: HttpRequest) => HttpRequest | Promise<HttpRequest>;
	/** Observe a failed request (for example to sign the person out on 401). It cannot swallow the error. */
	error?: (error: ApiError, request: HttpRequest) => void | Promise<void>;
};

/** Pauses, in milliseconds, between attempts. Only the listed methods are repeated, and only on a lost connection or a gateway status. */
export type RetryPolicy = {
	delaysMs: readonly number[];
	methods: readonly HttpMethod[];
	statuses: readonly number[];
};
