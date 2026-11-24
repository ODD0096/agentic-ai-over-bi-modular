// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { apiBaseUrl } from '@/config/api';
import { createHttpClient } from '@/core/http/client';
import { isApiError } from '@/core/http/errors';
import type { QueryParams } from '@/core/http/types';
import { failText } from '@/lib/failText';
import type { PageParams, ResponseWithError } from './types';

export type { QueryParams };

/**
 * @deprecated Use a service from `core/services` (Phase 2). This wrapper keeps the old call shape (a failed call
 * resolves with `{ error: true, message }` instead of throwing) on top of the one HTTP client, until every caller has moved.
 *
 * Query params for one page. Both are left out when they say nothing: the backend defaults to the head of the list and,
 * without a `limit`, to all of it, which keeps an unpaged call's URL free of noise.
 */
export const pageQuery = ({ skip, limit }: PageParams = {}): QueryParams => ({
	...(skip ? { skip } : {}),
	...(limit != null ? { limit } : {}),
});

const http = createHttpClient({ baseUrl: apiBaseUrl(), credentials: 'same-origin' });

type Legacy<T> = Promise<ResponseWithError<T>>;

// The previous client returned the body as is, and an empty string for an answer with no body.
const settle = async <T>(call: () => Promise<unknown>): Legacy<T> => {
	try {
		return ((await call()) ?? '') as ResponseWithError<T>;
	} catch (error) {
		return {
			message: isApiError(error) ? error.message : failText(0),
			error: true,
		} as ResponseWithError<T>;
	}
};

export const requests = {
	get: <OutputType>(url: string, params: QueryParams = {}, abortController?: AbortController) =>
		settle<OutputType>(() => http.get(url, { query: params, signal: abortController?.signal })),

	post: <OutputType>(url: string, data: unknown = {}, abortController?: AbortController) =>
		settle<OutputType>(() => http.post(url, data, { signal: abortController?.signal })),

	put: <OutputType>(url: string, data: unknown = {}, abortController?: AbortController) =>
		settle<OutputType>(() => http.put(url, data, { signal: abortController?.signal })),

	/** Like `post`, but for endpoints that respond with a file (e.g. a YAML export) rather than JSON. */
	postBlob: (url: string, data: unknown = {}, abortController?: AbortController) =>
		settle<{ blob: Blob }>(async () => ({
			blob: await http.post<Blob>(url, data, {
				responseType: 'blob',
				signal: abortController?.signal,
			}),
		})),

	/** Like `post`, but sends `FormData` (multipart) instead of a JSON body. */
	postForm: <OutputType>(
		url: string,
		formData: FormData,
		params: QueryParams = {},
		abortController?: AbortController,
	) =>
		settle<OutputType>(() =>
			http.post(url, formData, { query: params, signal: abortController?.signal }),
		),

	patch: <OutputType>(url: string, body: Record<string, unknown> = {}) =>
		settle<OutputType>(() => http.patch(url, body)),

	delete: <OutputType>(url: string, abortController?: AbortController) =>
		settle<OutputType>(() => http.delete(url, { signal: abortController?.signal })),
};
