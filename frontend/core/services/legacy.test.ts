// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { ApiError } from '@core/http/errors';
import { settled } from './legacy';

describe('settled', () => {
	const service = {
		ok: async (value: number) => ({ data: value }),
		refused: async (): Promise<{ data: number }> => {
			throw new ApiError(409, 'http', 'Name taken');
		},
		lost: async (): Promise<{ data: number }> => {
			throw new TypeError('Failed to fetch');
		},
	};
	const wrapped = settled(service);

	it('passes a successful answer through unchanged, with its arguments', async () => {
		expect(await wrapped.ok(3)).toEqual({ data: 3 });
	});

	it('turns a failure into the old { error, message } shape instead of rejecting', async () => {
		expect(await wrapped.refused()).toEqual({ error: true, message: 'Name taken' });
	});

	it('words a lost connection as the service not answering, never the raw exception', async () => {
		const result = await wrapped.lost();
		expect(result.error).toBe(true);
		expect(result.message).toMatch(/not answering/i);
	});
});
