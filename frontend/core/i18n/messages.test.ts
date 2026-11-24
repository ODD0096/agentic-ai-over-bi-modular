// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { LOCALES } from './config';
import { NAMESPACES, loadMessages } from './messages';

type Tree = { [key: string]: string | Tree };

/** Every message as `a.b.c` -> text. */
const flatten = (tree: Tree, prefix = ''): Record<string, string> =>
	Object.entries(tree).reduce<Record<string, string>>((out, [key, value]) => {
		const path = prefix ? `${prefix}.${key}` : key;
		return typeof value === 'string'
			? { ...out, [path]: value }
			: { ...out, ...flatten(value, path) };
	}, {});

/** The `{placeholders}` of a message, sorted. */
const placeholders = (text: string) => [...text.matchAll(/\{(\w+)/g)].map((m) => m[1]).sort();

describe('the message catalogue', () => {
	it('has every namespace in every language', async () => {
		for (const locale of LOCALES) {
			expect(Object.keys(await loadMessages(locale)).sort()).toEqual([...NAMESPACES].sort());
		}
	});

	it('has the same keys in English and Arabic, so no screen shows a missing message', async () => {
		const [en, ar] = await Promise.all([loadMessages('en'), loadMessages('ar')]);
		for (const namespace of NAMESPACES) {
			expect(Object.keys(flatten(ar[namespace] as Tree)).sort(), namespace).toEqual(
				Object.keys(flatten(en[namespace] as Tree)).sort(),
			);
		}
	});

	it('uses the same {placeholders} in both languages, and leaves no message empty', async () => {
		const [en, ar] = await Promise.all([loadMessages('en'), loadMessages('ar')]);
		for (const namespace of NAMESPACES) {
			const english = flatten(en[namespace] as Tree);
			const arabic = flatten(ar[namespace] as Tree);
			for (const [key, text] of Object.entries(english)) {
				expect(text.trim(), `${namespace}.${key} (en)`).not.toBe('');
				expect(arabic[key]?.trim(), `${namespace}.${key} (ar)`).toBeTruthy();
				expect(placeholders(arabic[key]), `${namespace}.${key}`).toEqual(
					placeholders(text),
				);
			}
		}
	});
});
