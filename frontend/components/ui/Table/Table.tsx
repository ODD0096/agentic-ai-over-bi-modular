// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import {
	forwardRef,
	type HTMLAttributes,
	type TdHTMLAttributes,
	type ThHTMLAttributes,
} from 'react';
import {
	PaginationArrowButton,
	PaginationItemRangeText,
	PaginationNavigationGroup,
	PaginationPageList,
	PaginationRoot,
} from '@nvidia/foundations-react-core';
import { EmptyState } from '@/components/ui/EmptyState';
import { Text } from '@/components/ui/Text';
import { cn } from '@/core/utils/cn';
import type { TableColumn, TableProps as LegacyTableProps } from '@/types/table';
import styles from './Table.module.css';

/* ---------------- Primitive shadcn-style table components ---------------- */

export const Table = forwardRef<HTMLTableElement, HTMLAttributes<HTMLTableElement>>(
	({ className, ...props }, ref) => (
		<div className={styles.container}>
			<table ref={ref} className={cn(styles.table, className)} {...props} />
		</div>
	),
);
Table.displayName = 'Table';

export const TableHeader = forwardRef<
	HTMLTableSectionElement,
	HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
	<thead ref={ref} className={cn('[&_tr]:border-b border-border', className)} {...props} />
));
TableHeader.displayName = 'TableHeader';

export const TableBody = forwardRef<
	HTMLTableSectionElement,
	HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
	<tbody
		ref={ref}
		className={cn(
			'[&_tr:last-child]:border-0 divide-y divide-zinc-100 dark:divide-zinc-800',
			className,
		)}
		{...props}
	/>
));
TableBody.displayName = 'TableBody';

export const TableFooter = forwardRef<
	HTMLTableSectionElement,
	HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
	<tfoot
		ref={ref}
		className={cn('border-t bg-muted/50 font-medium [&>tr]:last:border-b-0', className)}
		{...props}
	/>
));
TableFooter.displayName = 'TableFooter';

export const TableRow = forwardRef<HTMLTableRowElement, HTMLAttributes<HTMLTableRowElement>>(
	({ className, ...props }, ref) => (
		<tr
			ref={ref}
			className={cn(
				'border-b border-zinc-100 dark:border-zinc-800 transition-colors hover:bg-zinc-50 dark:hover:bg-zinc-800/40 data-[state=selected]:bg-muted',
				className,
			)}
			{...props}
		/>
	),
);
TableRow.displayName = 'TableRow';

export const TableHead = forwardRef<HTMLTableCellElement, ThHTMLAttributes<HTMLTableCellElement>>(
	({ className, ...props }, ref) => (
		<th ref={ref} className={cn(styles.th, className)} {...props} />
	),
);
TableHead.displayName = 'TableHead';

export const TableCell = forwardRef<HTMLTableCellElement, TdHTMLAttributes<HTMLTableCellElement>>(
	({ className, ...props }, ref) => (
		<td ref={ref} className={cn(styles.td, className)} {...props} />
	),
);
TableCell.displayName = 'TableCell';

export const TableCaption = forwardRef<
	HTMLTableCaptionElement,
	HTMLAttributes<HTMLTableCaptionElement>
>(({ className, ...props }, ref) => (
	<caption ref={ref} className={cn('mt-4 text-sm text-secondary', className)} {...props} />
));
TableCaption.displayName = 'TableCaption';

/* ---------------- Higher-level DataTable (backward compatible) ---------------- */

export const TABLE_THEAD_CLASSNAME =
	'border-b border-zinc-200 bg-zinc-50 text-left text-xs font-semibold text-body dark:border-zinc-800 dark:bg-zinc-800/60 dark:text-zinc-400';

const DEFAULT_CONTAINER =
	'overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900';

const DEFAULT_TBODY = 'divide-y divide-zinc-100 dark:divide-zinc-800';
const DEFAULT_ROW = 'transition-colors hover:bg-zinc-50 dark:hover:bg-zinc-800/40';

const stripHoverClasses = (classes: string): string =>
	classes
		.split(/\s+/)
		.filter((token) => token !== '' && !token.includes('hover:'))
		.join(' ');

const bodyCellClasses = <T,>(column: TableColumn<T>, cellClassName: string): string =>
	cn(
		cellClassName,
		'align-top',
		column.nowrap && 'whitespace-nowrap',
		column.truncate && (column.maxWidthClass ?? 'max-w-0'),
		column.className,
	);

const defaultRangeText = ({
	firstItemIndex,
	lastItemIndex,
	totalItems,
}: {
	firstItemIndex: number;
	lastItemIndex: number;
	totalItems: number;
}) => `${firstItemIndex}-${lastItemIndex} out of ${totalItems}`;

export const DataTable = <T,>({
	columns,
	rows,
	rowKey,
	pagination,
	layout = 'fixed',
	textClassName = 'text-sm',
	cellClassName = 'px-4 py-3',
	minWidthClass,
	containerClassName,
	theadClassName,
	bodyClassName,
	rowClassName,
	scrollClassName,
	className,
	onRowClick,
	rowClickIsPointerShortcut = false,
	emptyMessage,
}: LegacyTableProps<T>) => {
	const baseRowClassName = rowClassName ?? DEFAULT_ROW;
	const interactiveRowClassName = onRowClick
		? cn(baseRowClassName, 'cursor-pointer')
		: stripHoverClasses(baseRowClassName);
	const rowIsButton = onRowClick != null && !rowClickIsPointerShortcut;

	if (rows.length === 0) {
		return (
			<div className={cn(containerClassName ?? DEFAULT_CONTAINER, className)}>
				<EmptyState variant="inline" title={emptyMessage ?? '—'} />
			</div>
		);
	}

	const tableElement = (
		<table
			className={cn(
				'w-full',
				layout === 'fixed' && 'table-fixed',
				minWidthClass,
				textClassName,
			)}
		>
			<thead>
				<tr className={theadClassName ?? TABLE_THEAD_CLASSNAME}>
					{columns.map((column) => (
						<th
							key={column.key}
							className={cn(cellClassName, column.width, column.headerClassName)}
						>
							{column.header}
						</th>
					))}
				</tr>
			</thead>
			<tbody className={bodyClassName ?? DEFAULT_TBODY}>
				{rows.map((row, index) => (
					<tr
						key={rowKey(row, index)}
						className={interactiveRowClassName}
						onClick={
							onRowClick
								? (e) => {
										if (e.metaKey || e.ctrlKey || e.shiftKey) return;
										onRowClick(row, index);
									}
								: undefined
						}
						onKeyDown={
							rowIsButton
								? (e) => {
										if (e.target !== e.currentTarget) return;
										if (e.key === 'Enter' || e.key === ' ') {
											e.preventDefault();
											onRowClick(row, index);
										}
									}
								: undefined
						}
						role={rowIsButton ? 'button' : undefined}
						tabIndex={rowIsButton ? 0 : undefined}
					>
						{columns.map((column) => (
							<td key={column.key} className={bodyCellClasses(column, cellClassName)}>
								{column.truncate ? (
									<Text text={column.title?.(row)} focusable>
										{column.cell(row)}
									</Text>
								) : (
									column.cell(row)
								)}
							</td>
						))}
					</tr>
				))}
			</tbody>
		</table>
	);

	return (
		<div className={cn(containerClassName ?? DEFAULT_CONTAINER, className)}>
			{scrollClassName ? <div className={scrollClassName}>{tableElement}</div> : tableElement}
			{pagination && (
				<PaginationRoot
					totalItems={pagination.totalItems}
					pageSize={pagination.pageSize}
					page={pagination.page}
					onPageChange={pagination.onPageChange}
					className="border-t border-zinc-200 px-4 py-3 dark:border-zinc-800"
				>
					<PaginationNavigationGroup withTabs>
						<PaginationArrowButton direction="previous" />
						<PaginationPageList />
						<PaginationArrowButton direction="next" />
					</PaginationNavigationGroup>
					<PaginationItemRangeText
						rangeTextFormatFn={pagination.rangeTextFormatFn ?? defaultRangeText}
					/>
				</PaginationRoot>
			)}
		</div>
	);
};
