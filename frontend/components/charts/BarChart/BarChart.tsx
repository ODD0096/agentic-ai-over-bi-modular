// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './BarChart.module.css';

export type BarChartItem = {
	label: string;
	value: number;
	color?: string;
};

export type BarChartProps = {
	data: BarChartItem[];
	f?: Fmt;
	className?: string;
	emptyMessage?: string;
};

export function BarChart({
	data = [],
	f = 'number',
	className,
	emptyMessage = 'No chart data available',
}: BarChartProps) {
	if (!data || data.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const maxVal = Math.max(...data.map((d) => Math.abs(num(d.value) ?? 0)), 1);

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="bar-chart">
			<div className="flex flex-col gap-2.5">
				{data.map((item, index) => {
					const val = num(item.value) ?? 0;
					const isNegative = val < 0;
					const widthPct = Math.min(100, Math.max(2, (Math.abs(val) / maxVal) * 100));
					const color =
						item.color ??
						(isNegative ? NEGATIVE_COLOR : PALETTE[index % PALETTE.length]);

					return (
						<div key={item.label} className="flex flex-col gap-1">
							<div className="flex justify-between text-xs text-secondary">
								<span>{item.label}</span>
								<span className="font-medium tabular-nums text-heading">
									{fmt(val, f)}
								</span>
							</div>
							<div className="h-5 w-full rounded-md bg-zinc-100 dark:bg-zinc-800">
								<div
									data-testid="chart-mark"
									data-value={val}
									className={cn(styles.bar, 'h-full rounded-md')}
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
