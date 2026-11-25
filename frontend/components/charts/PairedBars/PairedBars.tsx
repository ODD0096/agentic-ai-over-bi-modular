// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './PairedBars.module.css';

export type PairedBarRow = {
	label: string;
	actual: number;
	budget: number;
};

export type PairedBarsProps = {
	data: PairedBarRow[];
	f?: Fmt;
	names?: [string, string];
	className?: string;
	emptyMessage?: string;
};

export function PairedBars({
	data = [],
	f = 'number',
	names = ['Actual', 'Budget'],
	className,
	emptyMessage = 'No chart data available',
}: PairedBarsProps) {
	if (!data || data.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const maxVal = Math.max(
		...data.flatMap((d) => [Math.abs(num(d.actual) ?? 0), Math.abs(num(d.budget) ?? 0)]),
		1,
	);

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="paired-bars-chart">
			<div className="flex items-center gap-4 text-xs text-secondary mb-3">
				<span className="flex items-center gap-1.5">
					<span
						className="h-2.5 w-2.5 rounded-sm"
						style={{ backgroundColor: PALETTE[0] }}
					/>
					{names[0]}
				</span>
				<span className="flex items-center gap-1.5">
					<span
						className="h-2.5 w-2.5 rounded-sm"
						style={{ backgroundColor: PALETTE[1] }}
					/>
					{names[1]}
				</span>
			</div>
			<div className="flex flex-col gap-3">
				{data.map((row) => {
					const actualVal = num(row.actual) ?? 0;
					const budgetVal = num(row.budget) ?? 0;
					const actualPct = Math.min(100, (Math.abs(actualVal) / maxVal) * 100);
					const budgetPct = Math.min(100, (Math.abs(budgetVal) / maxVal) * 100);

					return (
						<div key={row.label} className="flex flex-col gap-1">
							<div className="flex justify-between text-xs text-heading font-medium">
								<span>{row.label}</span>
								<span className="text-secondary tabular-nums">
									{fmt(actualVal, f)} / {fmt(budgetVal, f)}
								</span>
							</div>
							<div className="flex flex-col gap-1">
								<div className="h-3 w-full rounded bg-zinc-100 dark:bg-zinc-800">
									<div
										data-testid="chart-mark"
										data-value={actualVal}
										className={cn(styles.bar, 'h-full rounded')}
										style={{
											width: `${actualPct}%`,
											backgroundColor:
												actualVal < 0 ? NEGATIVE_COLOR : PALETTE[0],
										}}
									/>
								</div>
								<div className="h-3 w-full rounded bg-zinc-100 dark:bg-zinc-800">
									<div
										data-testid="chart-mark"
										data-value={budgetVal}
										className={cn(styles.bar, 'h-full rounded')}
										style={{
											width: `${budgetPct}%`,
											backgroundColor:
												budgetVal < 0 ? NEGATIVE_COLOR : PALETTE[1],
										}}
									/>
								</div>
							</div>
						</div>
					);
				})}
			</div>
		</div>
	);
}
