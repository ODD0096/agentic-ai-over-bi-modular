// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { Locale } from './config';

/**
 * Every namespace of the catalogue. A namespace is one feature's strings, in `messages/<locale>/<namespace>.json`. Add the file in
 * both languages and list it here; the typed keys and the parity test then cover it.
 */
export const NAMESPACES = ['common', 'tags', 'agentSettings', 'adminFeedback'] as const;
export type Namespace = (typeof NAMESPACES)[number];

/** The English catalogue is the source of the key types (see `types.d.ts`). */
export type Messages = { [N in Namespace]: Record<string, unknown> };

/** All namespaces of one language, keyed by namespace. */
export const loadMessages = async (locale: Locale): Promise<Messages> => {
	const entries = await Promise.all(
		NAMESPACES.map(async (namespace) => {
			const messagesModule = (await import(`./messages/${locale}/${namespace}.json`)) as {
				default: Record<string, unknown>;
			};
			return [namespace, messagesModule.default] as const;
		}),
	);
	return Object.fromEntries(entries) as Messages;
};
