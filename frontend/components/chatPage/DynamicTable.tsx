// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useMemo } from 'react';
import type { ParsedTable, TableRow } from '@/lib/parseSqlResponse';
import { EmptyState } from '@/common/EmptyState';
import { Table, TABLE_THEAD_CLASSNAME } from '@/common/Table';
import { EmptyStateVariant } from '@/enums/emptyState';
import { usePagination } from '@/hooks/usePagination';
import type { TableColumn } from '@/types/table';
import { columnLabel, formatValue, isFigure, isShareColumn, shareScale } from '@/lib/chat/formatValue';

type DynamicTableProps = {
	table: ParsedTable;
};

export const DynamicTable = ({ table }: DynamicTableProps) => {
	const { columns, rows } = table;
	const { skip, pageSize, pagination } = usePagination({ totalItems: rows.length });
	// A fresh array every render would re-render `Table` on every parent render,
	// which chat result sets are large enough to feel.
	const pageRows = useMemo(() => rows.slice(skip, skip + pageSize), [rows, skip, pageSize]);

	const tableColumns = useMemo<TableColumn<TableRow>[]>(
		() =>
			columns.map((col) => {
				const scale = isShareColumn(col) ? shareScale(rows.map((r) => r[col])) : undefined;
				return {
				key: col,
				header: columnLabel(col),
				truncate: true,
				maxWidthClass: 'max-w-[240px]',
				className: isFigure(rows[0]?.[col]) ? 'text-body text-right tabular-nums' : 'text-body',
				cell: (row: TableRow) => formatValue(col, row[col], scale),
				// the exact value stays one hover away
				title: (row: TableRow) => String(row[col] ?? ''),
				};
			}),
		[columns, rows],
	);

	if (columns.length === 0 || rows.length === 0) {
		return <EmptyState variant={EmptyStateVariant.Inline} title="No Data Available" />;
	}

	return (
		<Table
			columns={tableColumns}
			rows={pageRows}
			rowKey={(_, index) => String(index)}
			layout="auto"
			textClassName="text-xs"
			cellClassName="px-3 py-2"
			containerClassName="overflow-hidden rounded-lg border border-[var(--ff-border)] bg-[var(--ff-surface)]"
			theadClassName={`sticky top-0 ${TABLE_THEAD_CLASSNAME}`}
			bodyClassName="text-body"
			rowClassName="border-b border-[var(--ff-border-subtle)] last:border-b-0"
			scrollClassName="max-h-[478px] overflow-auto"
			pagination={pagination}
		/>
	);
};
