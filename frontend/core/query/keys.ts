// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * Every query key in the app, in one place.
 *
 * The key is what makes two components asking for the same thing one request: the root layout prefetches under it, every
 * picker subscribes to it, and a write invalidates it. Spelling a key twice would quietly give the app two caches, so no
 * `queryKey: [` literal belongs outside this file.
 *
 * Each domain's keys sit under one root (`['tags']`), so a write can invalidate the whole family by prefix.
 */
const TAGS = ['tags'] as const;
const ZONES = ['zones'] as const;
const CONNECTIONS = ['connections'] as const;
const OWNERS = ['owners'] as const;

export const queryKeys = {
	adminFeedback: {
		all: (userId: string) => ['adminFeedback', userId] as const,
		list: (userId: string, filter: string) => ['adminFeedback', userId, filter] as const,
	},
	agentSettings: { all: ['agentSettings'] as const },
	tags: {
		all: TAGS,
		vocabulary: () => [...TAGS, 'vocabulary'] as const,
	},
	zones: {
		all: ZONES,
		/** Per account: `zones` answers with what that user may see, so two accounts sharing a browser must not share a list. */
		list: (userId: string) => [...ZONES, 'list', userId] as const,
	},
	connections: {
		all: CONNECTIONS,
		/** Not per account: the list route strips credentials and answers every role the same. */
		list: () => [...CONNECTIONS, 'list'] as const,
	},
	owners: {
		all: OWNERS,
	},
} as const;
