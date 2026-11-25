// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { PALETTE, NEGATIVE_COLOR, num } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './Sparkline.module.css';

export type SparklineProps = {
	data: number[];
	width?: number;
	height?: number;
	color?: string;
	className?: string;
};

export function Sparkline({
	data = [],
	width = 80,
	height = 24,
	color,
	className,
}: SparklineProps) {
	if (!data || data.length === 0) {
		return <span className={cn('text-xs text-secondary', className)}>—</span>;
	}

	const validNums = data.map((v) => num(v) ?? 0);
	const min = Math.min(...validNums);
	const max = Math.max(...validNums);
	const range = max - min || 1;
	const lastVal = validNums[validNums.length - 1];
	const isNegative = lastVal < 0;

	const strokeColor = color ?? (isNegative ? NEGATIVE_COLOR : PALETTE[0]);
	const step = validNums.length > 1 ? (width - 4) / (validNums.length - 1) : 0;
	const points = validNums.map((v, i) => {
		const x = 2 + i * step;
		const y = height - 2 - ((v - min) / range) * (height - 4);
		return { x, y, val: v };
	});

	const pathD = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ');

	return (
		<span className={cn(styles.wrapper, className)} dir="ltr" data-testid="sparkline">
			<svg width={width} height={height} className={styles.svg}>
				<path
					d={pathD}
					fill="none"
					stroke={strokeColor}
					strokeWidth={1.5}
					strokeLinecap="round"
					strokeLinejoin="round"
				/>
				{points.map((p, i) => (
					<circle
						key={i}
						cx={p.x}
						cy={p.y}
						r={i === points.length - 1 ? 2.5 : 1}
						fill={p.val < 0 ? NEGATIVE_COLOR : strokeColor}
						data-testid="chart-mark"
						data-value={p.val}
					/>
				))}
			</svg>
		</span>
	);
}
