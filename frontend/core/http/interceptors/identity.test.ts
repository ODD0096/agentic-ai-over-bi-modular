// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { buildInternalIdentityHeaders } from '@lib/internalIdentity';
import type { HttpRequest } from '@core/http/types';

// `server-only` throws outside a server build by design; the module under test is only ever imported on the server.
vi.mock('server-only', () => ({}));

const { identityInterceptor } = await import('./identity');

const emptyRequest = (): HttpRequest => ({
	method: 'GET',
	url: '/api/x',
	headers: new Headers(),
});

describe('identityInterceptor', () => {
	beforeEach(() => {
		vi.stubEnv('INTERNAL_IDENTITY_SECRET', 'a'.repeat(40));
		vi.useFakeTimers();
		vi.setSystemTime(new Date('2026-11-24T12:00:00Z'));
	});
	afterEach(() => {
		vi.useRealTimers();
		vi.unstubAllEnvs();
	});

	it('sends exactly the headers the route handlers send today', async () => {
		const request = await identityInterceptor('user-1').request?.(emptyRequest());
		const expected = buildInternalIdentityHeaders('user-1');
		expect(Object.fromEntries(request!.headers.entries())).toEqual(expected);
	});

	it('covers the admin flag in the signature, as the route handlers do', async () => {
		const request = await identityInterceptor('user-1', { admin: true }).request?.(
			emptyRequest(),
		);
		const expected = buildInternalIdentityHeaders('user-1', { admin: true });
		expect(Object.fromEntries(request!.headers.entries())).toEqual(expected);
		expect(request!.headers.get('x-ecl-admin')).toBe('1');
	});

	it('replaces an identity the caller tried to set', async () => {
		const forged = emptyRequest();
		forged.headers.set('x-auto-ontology-user-id', 'someone-else');
		const request = await identityInterceptor('user-1').request?.(forged);
		expect(request!.headers.get('x-auto-ontology-user-id')).toBe('user-1');
	});
});
