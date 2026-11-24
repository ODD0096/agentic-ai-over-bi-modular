// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// Browser-safe exports. The server client lives in `./server` (it is `server-only`) and is imported from there.
export { browserHttp } from './browser';
export { createHttpClient, type HttpClient, type HttpClientConfig } from './client';
export { ApiError, isApiError, extractServerMessage, type ApiErrorCode } from './errors';
export { readLines, readSse, readTextChunks, type SseEvent } from './stream';
export { setUnauthorizedHandler, resetUnauthorizedGuard } from './interceptors/unauthorized';
export type {
	HttpMethod,
	Interceptor,
	QueryParams,
	RequestOptions,
	ResponseType,
	RetryPolicy,
} from './types';
