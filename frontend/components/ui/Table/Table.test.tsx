// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell, DataTable } from './Table';

describe('components/ui/Table', () => {
	it('renders composable table primitives', () => {
		render(
			<Table>
				<TableHeader>
					<TableRow>
						<TableHead>Column 1</TableHead>
					</TableRow>
				</TableHeader>
				<TableBody>
					<TableRow>
						<TableCell>Row 1 Value</TableCell>
					</TableRow>
				</TableBody>
			</Table>,
		);
		expect(screen.getByRole('table')).toBeInTheDocument();
		expect(screen.getByText('Column 1')).toBeInTheDocument();
		expect(screen.getByText('Row 1 Value')).toBeInTheDocument();
	});

	it('renders DataTable with columns and rows', () => {
		const columns = [{ key: 'name', header: 'Name', cell: (r: { name: string }) => r.name }];
		const rows = [{ name: 'Alice' }, { name: 'Bob' }];
		render(<DataTable columns={columns} rows={rows} rowKey={(r) => r.name} />);
		expect(screen.getByText('Alice')).toBeInTheDocument();
		expect(screen.getByText('Bob')).toBeInTheDocument();
	});
});
