// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

import { NODE_LIBRARY, matchNodeIconByName, resolveNodeIcon } from './nodeLibrary';
import type { NodeIconKind } from './nodeLibrary';

describe('node library', () => {
	it('has a file in public/nodes for every kind', () => {
		(Object.keys(NODE_LIBRARY) as NodeIconKind[]).forEach((kind) => {
			expect(existsSync(join(__dirname, '../../../public/nodes', `${kind}.svg`))).toBe(true);
		});
	});

	it.each([
		['Purchase Requisition', 'purchase_requisition'],
		['PURCHASE_ORDER_LINES', 'purchase_order'],
		['gl_journal_entries', 'journal'],
		['General Ledger Account', 'general_ledger'],
		['Cost Center', 'cost_center'],
		['Budget Code', 'budget_control'],
		['Balance Snapshot', 'balance'],
		['Legal Entity', 'business_unit'],
		['Position', 'people'],
		['fx_rate', 'currency'],
		['Fiscal Period', 'calendar'],
		['materialInventory', 'goods_material'],
	])('picks the icon for %s by name', (name, kind) => {
		expect(matchNodeIconByName(name)).toBe(kind);
	});

	it('falls back to the kind default, and lets structural kinds keep theirs', () => {
		expect(resolveNodeIcon({ kind: 'table', label: 'driver_actual' })).toBe('generic');
		expect(resolveNodeIcon({ kind: 'term', label: 'Driver Actual' })).toBe('term');
		expect(resolveNodeIcon({ kind: 'column', label: 'invoice_id' })).toBe('column');
		expect(resolveNodeIcon({ kind: 'term', label: 'Zone', hints: ['Business unit'] })).toBe(
			'business_unit',
		);
		expect(resolveNodeIcon({ kind: 'table', label: 'x', explicitKind: 'invoice' })).toBe(
			'invoice',
		);
	});
});
