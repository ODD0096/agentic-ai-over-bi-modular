// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { failText } from '@/lib/failText';

export type ApiErrorCode =
	| 'unauthorized'
	| 'forbidden'
	| 'not_found'
	| 'unavailable'
	| 'network'
	| 'aborted'
	| 'http';

/** Every failed call, whatever the transport: a status (0 when nothing answered), a code to branch on and a sentence to show. */
export class ApiError extends Error {
	readonly status: number;
	readonly code: ApiErrorCode;
	readonly details?: unknown;
	readonly requestId?: string;

	constructor(
		status: number,
		code: ApiErrorCode,
		message: string,
		options: { details?: unknown; requestId?: string } = {},
	) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
		this.code = code;
		this.details = options.details;
		this.requestId = options.requestId;
	}
}

export const isApiError = (value: unknown): value is ApiError => value instanceof ApiError;

/**
 * The message the server wrote: `detail` is FastAPI's shape, `error` is what the Next route handlers under app/api use.
 * Reading only one of them would surface "Request failed with status 400" for every message the other produced.
 */
export const extractServerMessage = (data: unknown): string | undefined => {
	if (data == null || typeof data !== 'object') return undefined;
	const { detail, error } = data as { detail?: unknown; error?: unknown };
	if (typeof detail === 'string') return detail;
	return typeof error === 'string' ? error : undefined;
};

const codeFor = (status: number): ApiErrorCode => {
	if (status === 401) return 'unauthorized';
	if (status === 403) return 'forbidden';
	if (status === 404) return 'not_found';
	if (status === 502 || status === 503) return 'unavailable';
	return 'http';
};

/** An error for an answer with an error status; `body` is what was read from it (parsed JSON, text or nothing). */
export const apiErrorFromResponse = (status: number, body: unknown, requestId?: string): ApiError =>
	new ApiError(status, codeFor(status), extractServerMessage(body) || failText(status), {
		details: body,
		requestId,
	});

/** An error for a request that never got an answer. */
export const networkError = (): ApiError => new ApiError(0, 'network', failText(0));

export const abortedError = (): ApiError => new ApiError(0, 'aborted', failText(0));
