// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './RankedList.module.css';

export type RankedListItem = {
	rank?: number;
	label: string;
	value: number;
	prev?: number;
	color?: string;
};

export type RankedListProps = {
	data?: RankedListItem[];
	rows?: Record<string, unknown>[];
	f?: Fmt;
	className?: string;
	emptyMessage?: string;
};

export function RankedList({
	data,
	rows,
	f = 'number',
	className,
	emptyMessage = 'No chart data available',
}: RankedListProps) {
	const items: RankedListItem[] =
		data ??
		(rows ?? []).map((r, i) => ({
			rank: typeof r.rank === 'number' ? r.rank : i + 1,
			label: String(r.label ?? r.name ?? ''),
			value: num(r.value) ?? 0,
			prev: r.prev !== undefined && r.prev !== null ? (num(r.prev) ?? undefined) : undefined,
		}));

	if (!items || items.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const maxVal = Math.max(...items.map((d) => Math.abs(num(d.value) ?? 0)), 1);

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="ranked-list">
			<div className="flex flex-col gap-2">
				{items.map((item, index) => {
					const val = num(item.value) ?? 0;
					const isNegative = val < 0;
					const widthPct = Math.min(100, Math.max(3, (Math.abs(val) / maxVal) * 100));
					const color =
						item.color ??
						(isNegative ? NEGATIVE_COLOR : PALETTE[index % PALETTE.length]);
					const rank = item.rank ?? index + 1;

					return (
						<div key={`${item.label}-${index}`} className="flex flex-col gap-1">
							<div className="flex items-center justify-between text-xs text-secondary">
								<span className="flex items-center gap-2">
									<span className="flex h-5 w-5 items-center justify-center rounded-full bg-zinc-100 text-[10px] font-semibold text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
										{rank}
									</span>
									<span className="font-medium text-heading">{item.label}</span>
								</span>
								<span className="font-medium tabular-nums text-heading">
									{fmt(val, f)}
								</span>
							</div>
							<div className="h-4 w-full rounded-md bg-zinc-100 dark:bg-zinc-800">
								<div
									data-testid="chart-mark"
									data-value={val}
									className={cn(styles.bar, 'h-full rounded-md transition-all')}
									style={{
										width: `${widthPct}%`,
										backgroundColor: color,
									}}
								/>
							</div>
						</div>
					);
				})}
			</div>
		</div>
	);
}
