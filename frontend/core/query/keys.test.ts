// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { queryKeys } from './keys';

// The root layout prefetches under these exact keys, and the browser subscribes under them; changing one silently splits the cache.
describe('queryKeys', () => {
	it('keeps the keys the app already uses', () => {
		expect(queryKeys.tags.vocabulary()).toEqual(['tags', 'vocabulary']);
		expect(queryKeys.zones.list('u1')).toEqual(['zones', 'list', 'u1']);
		expect(queryKeys.connections.list()).toEqual(['connections', 'list']);
		expect(queryKeys.owners.all).toEqual(['owners']);
	});

	it('puts every key of a domain under its root, so a write can invalidate the family by prefix', () => {
		expect(queryKeys.tags.vocabulary().slice(0, 1)).toEqual([...queryKeys.tags.all]);
		expect(queryKeys.zones.list('u1').slice(0, 1)).toEqual([...queryKeys.zones.all]);
		expect(queryKeys.connections.list().slice(0, 1)).toEqual([...queryKeys.connections.all]);
	});

	it('keeps two accounts apart for zones', () => {
		expect(queryKeys.zones.list('a')).not.toEqual(queryKeys.zones.list('b'));
	});
});
