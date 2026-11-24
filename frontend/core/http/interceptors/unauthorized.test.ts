// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@core/http/errors';
import type { HttpRequest } from '@core/http/types';
import {
	redirectToLogin,
	resetUnauthorizedGuard,
	setUnauthorizedHandler,
	unauthorizedInterceptor,
} from './unauthorized';

const request = {} as HttpRequest;
const unauthorized = new ApiError(401, 'unauthorized', 'no');

const stubWindow = (pathname: string, search = '') => {
	const location = { pathname, search, href: '' };
	vi.stubGlobal('window', { location });
	return location;
};

describe('unauthorizedInterceptor', () => {
	beforeEach(() => resetUnauthorizedGuard());
	afterEach(() => vi.unstubAllGlobals());

	it('runs the handler once however many requests fail together', async () => {
		stubWindow('/data');
		const handler = vi.fn();
		const previous = setUnauthorizedHandler(handler);
		await unauthorizedInterceptor.error?.(unauthorized, request);
		await unauthorizedInterceptor.error?.(unauthorized, request);
		setUnauthorizedHandler(previous);
		expect(handler).toHaveBeenCalledTimes(1);
	});

	it('ignores a 403 and any other status: a missing permission is not a lost session', async () => {
		stubWindow('/data');
		const handler = vi.fn();
		const previous = setUnauthorizedHandler(handler);
		await unauthorizedInterceptor.error?.(new ApiError(403, 'forbidden', 'no'), request);
		await unauthorizedInterceptor.error?.(new ApiError(500, 'http', 'no'), request);
		setUnauthorizedHandler(previous);
		expect(handler).not.toHaveBeenCalled();
	});

	it('does nothing outside a browser', async () => {
		const handler = vi.fn();
		const previous = setUnauthorizedHandler(handler);
		await unauthorizedInterceptor.error?.(unauthorized, request);
		setUnauthorizedHandler(previous);
		expect(handler).not.toHaveBeenCalled();
	});
});

describe('redirectToLogin', () => {
	afterEach(() => vi.unstubAllGlobals());

	it('sends the person to sign in and back to where they were', () => {
		const location = stubWindow('/data', '?tab=tables');
		redirectToLogin();
		expect(location.href).toBe('/login?next=%2Fdata%3Ftab%3Dtables');
	});

	it('does not redirect from a page a signed-out person is meant to see', () => {
		const location = stubWindow('/login');
		redirectToLogin();
		expect(location.href).toBe('');
	});
});
