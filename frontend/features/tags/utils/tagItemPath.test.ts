// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { TagItemType } from '@/enums/tags';
import type { TagItem } from '@/types/tags';
import { tagItemPath } from './tagItemPath';

const item = (fields: Partial<TagItem>) =>
	({ id: 'x', type: TagItemType.Term, ...fields }) as TagItem;

describe('tagItemPath', () => {
	it('sends a term to its glossary page', () => {
		expect(tagItemPath(item({ id: 'a b', type: TagItemType.Term }))).toBe('/terms?focus=a%20b');
	});

	it('addresses a catalog node by its whole chain of ids', () => {
		expect(
			tagItemPath(
				item({ type: TagItemType.Table, database_id: 'd', schema_id: 's', id: 't' }),
			),
		).toBe('/data?focus=d%7Cs%7Ct');
		expect(
			tagItemPath(
				item({
					type: TagItemType.Column,
					database_id: 'd',
					schema_id: 's',
					table_id: 't',
					id: 'c',
				}),
			),
		).toBe('/data?focus=d%7Cs%7Ct%7Cc');
	});

	it('refuses a chain with a gap rather than opening an ancestor by mistake', () => {
		expect(
			tagItemPath(
				item({ type: TagItemType.Table, database_id: 'd', schema_id: null, id: 't' }),
			),
		).toBeNull();
	});

	it('opens an attribute inside its term, naming the kind', () => {
		expect(tagItemPath(item({ type: TagItemType.SqlAttribute, term_id: 'T', id: 'a' }))).toBe(
			'/terms?focus=T&sqlAttr=a',
		);
		expect(
			tagItemPath(item({ type: TagItemType.ColumnAttribute, term_id: 'T', id: 'a' })),
		).toBe('/terms?focus=T&colAttr=a');
		expect(
			tagItemPath(item({ type: TagItemType.SqlAttribute, term_id: null, id: 'a' })),
		).toBeNull();
	});
});
