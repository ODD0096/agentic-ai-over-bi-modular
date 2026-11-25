// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './ColumnChart.module.css';

export type ColumnChartItem = {
	x: string | number;
	value: number;
	color?: string;
};

export type ColumnChartProps = {
	data: ColumnChartItem[];
	f?: Fmt;
	height?: number;
	className?: string;
	emptyMessage?: string;
};

export function ColumnChart({
	data = [],
	f = 'number',
	height = 200,
	className,
	emptyMessage = 'No chart data available',
}: ColumnChartProps) {
	if (!data || data.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const maxVal = Math.max(...data.map((d) => Math.abs(num(d.value) ?? 0)), 1);

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="column-chart">
			<div className="flex items-end justify-between gap-2 pt-6" style={{ height }}>
				{data.map((item, index) => {
					const val = num(item.value) ?? 0;
					const isNegative = val < 0;
					const heightPct = Math.min(100, Math.max(4, (Math.abs(val) / maxVal) * 100));
					const color =
						item.color ??
						(isNegative ? NEGATIVE_COLOR : PALETTE[index % PALETTE.length]);

					return (
						<div
							key={item.x}
							className="flex flex-1 flex-col items-center gap-1.5 h-full justify-end"
						>
							<span className="text-[10px] tabular-nums text-secondary font-medium">
								{fmt(val, f)}
							</span>
							<div
								data-testid="chart-mark"
								data-value={val}
								className={cn(styles.column, 'w-full max-w-8 rounded-t-sm')}
								style={{
									height: `${heightPct}%`,
									backgroundColor: color,
								}}
							/>
							<span className="text-xs text-secondary truncate max-w-full">
								{item.x}
							</span>
						</div>
					);
				})}
			</div>
		</div>
	);
}
